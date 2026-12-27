"""Local multilingual sentence embeddings + partial one-to-one assignment."""
from collections import Counter
from functools import lru_cache
import re,os
import numpy as np
import engine as E

def parse(text):
    out=[]
    # Only an InkLeaf key is binding. Ordinary numbered lists may be reordered.
    for raw in text.splitlines():
        s=raw.strip('\ufeff \t')
        if not s or s.startswith(('```','# ','## ','### ')):continue
        s=re.sub(r'\*\*|__','',s)
        s=re.sub(r'^(?:[-*•>·]\s+|(?:[（(【\[]?\d{1,4}[)）.、．\]】]+)\s*)','',s).strip()
        m=re.match(r'^[\[【(（]?\s*[Pp]\s*(\d{1,5})\s*[-—_－–]\s*(\d{1,5})\s*[\]】)）]?\s*[:：]?\s*',s)
        key=(int(m[1]),int(m[2])) if m else None
        if m:s=s[m.end():]
        elif re.fullmatch(r'(?:以下是.*(?:翻译|对白|译文|台词).*|(?:中文)?(?:翻译|对白|译文|台词)(?:如下)?[：:]?|[-|: ]+)',s):continue
        if '→' in s and re.search('[一-鿿]',s.split('→')[-1]):s=s.split('→')[-1].strip()
        s=re.sub(r'^(?:中文(?:译文)?|翻译|译文|旁白|角色[\w]{1,5}|[A-Za-z甲乙丙丁]|男主|女主)\s*[:：]\s*','',s)
        if len(s)>1 and (s[0],s[-1]) in [('“','”'),('「','」'),('"','"'),('『','』')]:s=s[1:-1].strip()
        if s:out.append((s.replace('\\n','\n'),key))
    if not out:raise ValueError('请粘贴中文对白，每个气泡一行。')
    if any(len(s)>500 for s,k in out):raise ValueError('有一条超过 500 字。请按气泡换行。')
    return out

def ocr(image,comic=False):
    import region
    r=region.reader('zh')
    if comic:
        blocks=r(image)
        return [(b['src'],((x+w/2)/image.width,(y+h/2)/image.height))
                for b in blocks for x,y,w,h in [b['rect']] if b['src'].strip()]
    arr=E.cv.cvtColor(np.asarray(image),E.cv.COLOR_RGB2BGR)
    H,W=arr.shape[:2]; lines=[]
    # Tile a tall chat screenshot so small text is not lost by the detector.
    for start in range(0,H,1520):
        top=max(0,start-80);bot=min(H,start+1600)
        for x,y,w,h in r.detect(arr[top:bot]):
            y+=top
            if not start<=y+h/2<start+1520:continue
            txt,score=r.read(arr[y:y+h,x:x+w])
            if score>=.50 and txt:lines.append((y+h/2,x,h,txt))
    rows=[]
    for y,x,h,txt in sorted(lines):
        if not rows or abs(rows[-1][0]-y)>.4*h:rows.append((y,[]))
        rows[-1][1].append((x,txt))
    return [(' '.join(t for x,t in sorted(items)),None) for y,items in rows]

@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort,sentencepiece as sp
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=min(4,os.cpu_count() or 1);opts.inter_op_num_threads=1
    ort.disable_telemetry_events()
    path=E.MODELS/'match.onnx'
    if not path.exists():raise ValueError('缺少语义匹配模型。源码版请先运行 python fetch_models.py match。')
    return sp.SentencePieceProcessor(model_proto=(E.MODELS/'match.spm').read_bytes()),ort.InferenceSession(str(path),opts,providers=['CPUExecutionProvider'])

def vectors(texts,log,stop):
    sp,model=encoder()
    result=np.zeros((len(texts),384),np.float32)
    tokens=[[0]+[i+1 if i else 3 for i in sp.encode(' '.join(t.split()))[:126]]+[2] for t in texts]
    idx=sorted(range(len(tokens)),key=lambda i:len(tokens[i]))
    for start in range(0,len(idx),12):
        if stop():raise InterruptedError('已取消匹配。')
        ids=idx[start:start+12];batch=[tokens[i] for i in ids]
        n=max(map(len,batch));a=np.array([row+[1]*(n-len(row)) for row in batch],np.int64)
        mask=(a!=1).astype(np.int64)
        out=model.run(None,dict(input_ids=a,attention_mask=mask,token_type_ids=np.zeros_like(a)))[0]
        means=(out*mask[:,:,None]).sum(1)
        result[ids]=means/np.maximum(1e-9,np.linalg.norm(means,axis=1,keepdims=True))
        log(f'比较跨语言语义   {start+len(ids)} / {len(tokens)}')
    return result

def assign(weights,stop=lambda:False):
    # Hungarian shortest augmenting paths. Extra zero-utility slots allow misses.
    n,m=weights.shape
    cost=np.pad(-weights.astype(float),((0,0),(0,n)))
    u=np.zeros(n+1);v=np.zeros(m+n+1);p=np.zeros(m+n+1,int);prev=p.copy()
    for i in range(1,n+1):
        if stop():raise InterruptedError()
        p[0]=i;j=0;dist=np.full(m+n,np.inf);used=np.zeros(m+n+1,bool)
        while p[j]:
            used[j]=True;r=p[j]
            cur=cost[r-1]-u[r]-v[1:]
            mask=(cur<dist)&~used[1:]
            dist[mask]=cur[mask];prev[1:][mask]=j
            nxt=np.where(used[1:],np.inf,dist).argmin()
            delta=dist[nxt];u[p[used]]+=delta;v[used]-=delta
            dist[~used[1:]]-=delta;j=nxt+1
        while j:
            a=prev[j];p[j]=p[a];j=a
    return {p[j]-1:j-1 for j in range(1,m+1) if p[j] and weights[p[j]-1,j-1]>0}

def normalize(s):
    return re.sub(r'[\W_]+','',s).lower()

def match(rows,items,positions=None,locations=None,log=lambda t:None,stop=lambda:False):
    keys=list(rows);source=[rows[k]['src'] for k in keys];targets=[t for t,k in items]
    if not keys:raise ValueError('没有可用的原文，请先识别漫画。')
    if max(len(keys),len(items))>500:raise ValueError('请分批匹配，每次最多 500 条原文和 500 条译文。')
    log('正在加载本地跨语言模型…')
    vec=vectors(source+targets,log,stop)
    sem=vec[len(keys):]@vec[:len(keys)].T
    sem=np.clip(sem,-1,1)
    n,m=sem.shape
    si=np.arange(n)[:,None];sj=np.arange(m)[None,:]
    weight=sem-.31+.024*(.5-abs((si+.5)/n-(sj+.5)/m))
    geom=np.zeros_like(sem)
    if positions and locations:
        for i,pos in enumerate(positions):
            if pos is None:continue
            for j,loc in enumerate(locations):
                dist=np.hypot(pos[0]-loc[0],pos[1]-loc[1])
                geom[i,j]=max(0.,1-dist/.22)
        weight+=.32*geom
    explicit=Counter(k for t,k in items if k)
    for i,(s,k) in enumerate(items):
        if k:
            weight[i,:]=-2
            if k in rows and explicit[k]==1:
                j=keys.index(k);weight[:,j]=-2;weight[i,j]=3
    chosen=assign(weight,stop)
    reps=Counter(map(normalize,source));dups=Counter(map(normalize,targets))
    result=[]
    for i,(s,k) in enumerate(items):
        j=chosen.get(i)
        if j is None:
            why=('重复编号' if explicit[k]>1 else '未知编号') if k else '未匹配'
            result.append((None,False,why,None));continue
        value=float(sem[i,j])
        alt=max(np.delete(sem[i],j),default=-1.)
        other=max(np.delete(sem[:,j],i),default=-1.)
        gap=min(value-alt,value-other)
        short=min(len(normalize(s)),len(normalize(source[j])))<=2
        dup=reps[normalize(source[j])]>1 or dups[normalize(s)]>1
        if k:ok,why=True,'按编号'
        elif dup:ok,why=False,'重复句'
        elif short:ok,why=False,'短句'
        elif value>=.55 and gap>=.075:ok,why=True,'语义匹配'
        elif geom[i,j]>.75 and value>=.46 and value>=alt-.04:ok,why=True,'语义＋位置'
        else:ok,why=False,'待核对'
        result.append((keys[j],ok,why,value))
    return result
