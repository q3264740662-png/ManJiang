"""Offline OCR, bubble layout and image export for InkLeaf."""
from pathlib import Path
import math, os, re, functools
from PIL import Image,ImageFont,ImageDraw,ImageOps,ImageColor
import cv2 as cv
import numpy as np

ROOT=Path(__file__).resolve().parent
MODELS=ROOT/'models'
FONT=ROOT/'fonts/ChillRoundM.ttf'
cv.setNumThreads(2)
def load(path):
    with Image.open(path) as f:
        im=ImageOps.exif_transpose(f)
        if 'A' in im.getbands() or 'transparency' in im.info:
            rgba=im.convert('RGBA')
            bg=Image.new('RGB',im.size,'white')
            bg.paste(rgba,mask=rgba.getchannel('A'))
            return bg
        return im.convert('RGB')

def box(x,y,r,b,W,H):
    x,y=max(0,min(W-1,round(x))),max(0,min(H-1,round(y)))
    return [x,y,max(1,min(round(r),W)-x),max(1,min(round(b),H)-y)]

def union(rs):
    x=min(r[0] for r in rs); y=min(r[1] for r in rs)
    return [x,y,max(r[0]+r[2] for r in rs)-x,max(r[1]+r[3] for r in rs)-y]

def pad(rect,t,W,H):
    x,y,w,h=rect
    return box(x-t,y-t,x+w+t,y+h+t,W,H)

def block(rect,src='',zh='',color='#22232b',shape='oval',erase='smart',areas=None):
    return dict(rect=rect,areas=areas or [rect.copy()],src=src,zh=zh,color=color,shape=shape,erase=erase,
                size=0,stroke=0,gap=20,origin=rect.copy())

def cuts(im):
    W,H=im.size
    if W<8 or H<24:return []
    a=np.array(im.convert('L').resize((min(W,600),H)))
    white=(a>242).mean(1); dark=(a<15).mean(1)
    mask=(white>.986)|(dark>.985)
    spans=np.flatnonzero(np.diff(np.r_[0,mask.astype(int),0])).reshape(-1,2)
    result=[]
    for y,z in spans:
        c=int((y+z)//2)
        if z-y<max(3,W//350) or c-(result[-1] if result else 0)<W*.15 or H-c<W*.15:continue
        if y==0 or z==H:continue
        result.append(c)
    return result

def ranges(im,page):
    bounds=[0]+sorted(set(v for v in page['cuts'] if 0<v<im.height))+[im.height]
    pairs=list(map(list,zip(bounds,bounds[1:])))
    if page.get('protect',True):
        for i,cut in enumerate(bounds[1:-1]):
            for b in page['blocks']:
                x,y,w,h=b['rect']
                if y<cut<y+h:
                    if y+h/2>=cut:pairs[i+1][0]=min(pairs[i+1][0],max(y-3,0))
                    else:pairs[i][1]=max(pairs[i][1],min(im.height,y+h+3))
    return pairs

def korean_spacing(text,strip):
    """Recover clear word boundaries when the recognizer omitted all spaces."""
    if ' ' in text or len(text)<4 or not re.fullmatch(r'[가-힣]+[!?.,~…]*',text):return text
    gray=cv.cvtColor(strip,cv.COLOR_BGR2GRAY)
    if np.median(gray)<118:gray=255-gray
    lo,hi=np.percentile(gray,[5,85])
    if hi-lo<15:return text
    ink=gray<lo+.64*(hi-lo)
    cols=ink.sum(0)>max(0,gray.shape[0]*.035)
    spans=np.flatnonzero(np.diff(np.r_[0,cols,0].astype('int32'))).reshape(-1,2)
    if len(spans)<2:return text
    start,end=spans[0,0],spans[-1,1]
    n=len(re.match('[가-힣]+',text)[0])
    width=(end-start)/(n+.38*(len(text)-n))
    gaps=spans[1:,0]-spans[:-1,1]
    positions=set()
    for i,d in enumerate(gaps):
        if d<max(width*.36,np.median(gaps)*1.8,3):continue
        pos=(spans[i,1]+d/2-start)/width
        k=round(pos)
        if 0<k<n and abs(pos-k)<.36:positions.add(k)
    return ''.join((' ' if j in positions else '')+ch for j,ch in enumerate(text))

class Reader:
    def __init__(self,lang):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        opt=ort.SessionOptions()
        opt.intra_op_num_threads=min(4,os.cpu_count() or 2)
        opt.inter_op_num_threads=1
        def sess(name):
            return ort.InferenceSession((MODELS/name).read_bytes(),opt,providers=['CPUExecutionProvider'])
        self.det=sess('ch_PP-OCRv4_det_infer.onnx')
        self.rec=sess({'en':'en.onnx','ja':'japan.onnx','ko':'korean.onnx','zh':'zh.onnx'}[lang])
        self.lang=lang
        self.chars=['']+self.rec.get_modelmeta().custom_metadata_map['character'].splitlines()+[' ']
    @staticmethod
    def run(model,a):
        return model.run(None,{model.get_inputs()[0].name:a.transpose(2,0,1)[None].astype('float32')})[0][0]
    def detect(self,arr):
        H,W=arr.shape[:2]; scale=min(2,1500/W,2300/H)
        w,h=[max(32,round(d*scale/32)*32) for d in (W,H)]
        a=cv.resize(arr,(w,h),interpolation=cv.INTER_CUBIC)
        a=(a/np.float32(255.)-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
        prob=self.run(self.det,a)[0]
        cnts=cv.findContours((prob>.28).astype('uint8'),cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]
        rects=[]
        for c in cnts:
            x,y,b,d=cv.boundingRect(c)
            if min(b,d)<4 or cv.contourArea(c)<22:continue
            if prob[y:y+d,x:x+b].mean()<.35:continue
            pad=.51*min(b,d)
            r=box((x-pad)*W/w,(y-pad)*H/h,(x+b+pad)*W/w,(y+d+pad)*H/h,W,H)
            rects.append(r)
        return rects
    def read(self,a):
        h,w=a.shape[:2]
        if h>1.8*w:a=np.rot90(a); h,w=w,h
        rw=max(8,min(1536,round(w*48/h)))
        inp=np.zeros((48,max(rw,160),3),np.float32)
        inp[:,:rw]=cv.resize(a,(rw,48)).astype(np.float32)/127.5-1
        probs=self.run(self.rec,inp)
        last=-1; words=[]; conf=[]
        for i,idx in enumerate(probs.argmax(1)):
            if idx and idx!=last and idx<len(self.chars):
                words.append(self.chars[idx]); conf.append(probs[i,idx])
            last=idx
        text=''.join(words).strip()
        if self.lang=='ko':text=korean_spacing(text,a)
        return text,float(np.mean(conf)) if conf else 0.
    def __call__(self,im):
        rgb=np.asarray(im); arr=cv.cvtColor(rgb,cv.COLOR_RGB2BGR)
        H,W=arr.shape[:2]; lines=[]
        tile=max(1400,round(W*1.65)); overlap=round(tile*.13)
        for top in range(0,H,tile-overlap):
            for x,y,w,h in self.detect(arr[top:top+tile]):
                if top and y+h/2<overlap/2:continue
                if top+tile<H and y+h/2>=tile-overlap/2:continue
                y+=top
                if self.lang=='ko':
                    x,y,w,h=pad([x,y,w,h],max(1,round(h*.10)),W,H)
                s,score=self.read(arr[y:y+h,x:x+w])
                if score>=.52 and s and any(c.isalnum() for c in s):lines.append(([x,y,w,h],s))
            if top+tile>=H:break
        return group(rgb,lines,self.lang)

def bubbles(rgb):
    H,W=rgb.shape[:2]
    light=(rgb.min(2)>214).astype(np.uint8)
    out=[]
    for k in [1,3,5]:
        bw=cv.morphologyEx(light,cv.MORPH_OPEN,np.ones((k,k),np.uint8)) if k>1 else light
        for c in cv.findContours(bw,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv.boundingRect(c); area=cv.contourArea(c,oriented=True)
            if area>=0 or min(w,h)<max(24,.035*W) or w>.94*W or max(w,h)>1.35*W or -area<w*h*.50:continue
            if any(abs(x-X)+abs(y-Y)+abs(w-A)+abs(h-B)<10 for X,Y,A,B in out):continue
            out.append([x,y,w,h])
    return sorted(out,key=lambda r:r[2]*r[3])

def group(rgb,lines,lang):
    H,W=rgb.shape[:2]; bs=bubbles(rgb); groups={}
    for r,s in sorted(lines,key=lambda t:t[0][1]):
        x,y,w,h=r; cx=x+w/2; cy=y+h/2
        idx=next((j for j,(a,b,u,v) in enumerate(bs) if a<cx<a+u and b<cy<b+v
                  and u>=w*.8 and v>=h*1.2 and u<max(w*12,100) and v<max(h*20,100)),None)
        if idx is None:
            for key,g in groups.items():
                if key>=0:continue
                l,t,m,n=g[-1][0]
                if abs(cx-l-m/2)<.42*max(w,m) and -.35*h<y-t-n<.72*max(n,h) and .5<h/n<2:
                    idx=key;break
        if idx is None:idx=-1-len(groups)
        groups.setdefault(idx,[]).append((r,s))
    result=[]
    for idx,g in groups.items():
        g.sort(key=lambda t:t[0][1]); rs=[r for r,s in g]
        r=union(rs); x,y,w,h=r
        if idx>=0:
            rect=bs[idx]; shape='oval'
        else:
            rect=pad(r,max(3,min(w,h)*.13),W,H);shape='rect'
        pixels=np.vstack([rgb[b:b+v,a:a+u].reshape(-1,3) for a,b,u,v in rs])
        lum=pixels.mean(1); colored=pixels[(np.ptp(pixels,axis=1)>44)&(lum<215)]
        fg=colored[ np.ptp(colored,axis=1)>=np.percentile(np.ptp(colored,axis=1),60) ] if len(colored)>.045*len(pixels) else pixels[lum<=np.percentile(lum,12)]
        color='#%02x%02x%02x'%tuple(np.median(fg,axis=0).astype(int))
        src=('' if lang in ('ja','zh') else ' ').join(s for r,s in g)
        if lang=='en':
            src=re.sub(r"(?i)\b(you|we|they)ve\b",r"\1've",src)
            src=re.sub(r"(?i)\b(promised|thought|said) wed (?=\w)",r"\1 we'd ",src)
            src=re.sub(r"(?i)\b(it's|that's|i'm)not\b",r"\1 not",src)
            src=re.sub(r"(?i)\bputit\b","put it",src)
            src=re.sub(r"(?<!\w)l (?=understand|know|think|want|can)","I ",src)
            src=re.sub(r"(?<=[a-z])\.(?=[A-Z])",". ",src)
        obj=block(rect,src,color=color,shape=shape,areas=rs)
        obj['lang']=lang
        if idx>=0:obj['bubble']=rect.copy()
        if lang=='en' and idx<0 and src.isupper() and len(src)<14:
            obj['effect']=True
        result.append(obj)
    return sorted(result,key=lambda b:(b['rect'][1],b['rect'][0]))

def clean(im,b):
    mode=b['erase']
    if mode=='none':return
    W,H=im.size
    areas=b['areas']
    if mode=='smart' and b.get('bubble'):
        bx,by,bw,bh=b['bubble']
        if np.mean(np.asarray(im.crop((bx,by,bx+bw,by+bh))).min(2)>231)>.53:
            ImageDraw.Draw(im).ellipse((bx+3,by+3,bx+bw-4,by+bh-4),fill='white')
    x,y,w,h=pad(union(areas),max(8,round(W*.012)),W,H)
    a=np.array(im.crop((x,y,x+w,y+h)))
    mask=np.zeros((h,w),np.uint8)
    for l,t,u,v in areas:
        l,t,u,v=pad([l,t,u,v],0 if mode=='white' else max(2,round(min(u,v)*.2)),W,H)
        mask[max(0,t-y):t+v-y,max(0,l-x):l+u-x]=255
    if mode=='white':a[mask!=0]=255
    else:
        gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
        if mode=='smart' and (gray[mask!=0]>228).mean()>.46:
            dark=(a.min(2)<231).astype(np.uint8)
            num,idx,stats,_=cv.connectedComponentsWithStats(dark)
            keep=np.ones(num,np.uint8);keep[0]=0
            # Preserve the border and any long strokes entering from outside the OCR area.
            for i,(l,t,u,v,n) in enumerate(stats[1:],1):
                if (l==0 or t==0 or l+u>=w or t+v>=h or
                    (u>.78*w and v>.62*h) or n>.36*w*h):keep[i]=0
            delete=(keep[idx] & (mask>0)).astype(np.uint8)
            delete|=((np.ptp(a,2)>22)&(gray>48)&(mask!=0)).astype(np.uint8)
            delete=cv.dilate(delete,np.ones((3,3),np.uint8))
            safe=(keep[idx]==0)&(idx!=0)&(np.ptp(a,2)<22)
            a[(delete>0)&(~safe)]=np.median(a[gray>228],axis=0)
        else:
            base=np.median(gray[mask>0])
            contrast=np.abs(gray.astype(float)-base)>max(20,gray[mask>0].std()*.85)
            ink=cv.dilate((contrast&(mask!=0)).astype(np.uint8),np.ones((3,3),np.uint8))
            a=cv.inpaint(a,ink,3,cv.INPAINT_TELEA)
    im.paste(Image.fromarray(a),(x,y))

@functools.lru_cache(128)
def font(path,sz):
    return ImageFont.truetype(path,sz,layout_engine=ImageFont.Layout.BASIC)

def layout(b,W,path=FONT):
    return _layout(b['zh'],tuple(b['rect']),b['size'],b['gap'],b['stroke'],b['shape'],W,str(path))

@functools.lru_cache(maxsize=512)
def _layout(zh,rect,sz,gap,stroke,shape,W,path):
    b=dict(zh=zh,rect=rect,size=sz,gap=gap,stroke=stroke,shape=shape)
    text=b['zh'].strip()
    if not text:return [],0
    if len(text)>500:raise ValueError('译文太长，请拆成多个框。')
    x,y,w,h=b['rect']; sw=b['stroke']
    cap=b['size'] or max(16,round(W*.029))
    # Each line fits the narrowest chord occupied by its ink, including the outline.
    for size in range(min(cap,h,w,320),5,-1):
        f=font(str(path),size); leading=round(size*(1+b['gap']/100))
        fh=max(size,f.getbbox('国')[3]-f.getbbox('国')[1])+sw*2
        maxrows=1+(h-4-fh)//leading
        if maxrows<=0:continue
        if len(text.replace('\n',''))*size*.4>w*maxrows:continue
        lines=[]
        for par in text.split('\n'):
            cur=''
            for ch in par:
                if cur and f.getlength(cur+ch)>w-6-2*sw:
                    lines.append(cur);cur=''
                cur+=ch
            lines.append(cur)
        if len(lines)>maxrows:continue
        if '\n' in text and size>9 and len(lines)>len(text.split('\n')):continue
        for n in range(len(lines),min(maxrows,len(text))+1):
            total=fh+leading*(n-1)
            if total>h-4:break
            widths=[]; centers=[]
            for j in range(n):
                dy=(j-(n-1)/2)*leading
                fraction=(abs(dy)+fh/2)/(h/2-1)
                allowed=math.sqrt(max(0,1-fraction**2)) if b['shape']=='oval' else 1
                widths.append(math.floor((w-6)*allowed)-2*sw-2)
                centers.append(y+h/2+dy)
            if min(widths)<1:continue
            @functools.lru_cache(None)
            def solve(j,i):
                if j==n:return (0,[]) if i==len(text) else None
                if i>=len(text):return None
                best=None
                for stop in range(i+1,min(i+int(widths[j]/size*5)+2,len(text)+1)+1):
                    line=text[i:stop]
                    if '\n' in line:break
                    l,t,r,bt=f.getbbox(line,stroke_width=sw)
                    width=r-l
                    if width>widths[j]+2*sw:break
                    nxt=stop+(stop<len(text) and text[stop]=='\n')
                    if len(text)-nxt<n-j-1:break
                    if n-j==1 and nxt<len(text):continue
                    rest=solve(j+1,nxt)
                    if rest is None:continue
                    score=rest[0]+(1-width/(widths[j]+2*sw))**2
                    if line[0] in '，。！？：；、…》”」）' and i:score+=2
                    if line[-1] in '《“「（':score+=1.5
                    if line[-1] in '，。！？：；、…':score-=.14
                    if len(line)==1 and n>1:score+=.18
                    if best is None or score<best[0]:best=(score,[line]+rest[1])
                    if nxt>stop:break
                return best
            if n>160 or ('\n' in text and n>len(text.split('\n')) and size>9):break
            res=solve(0,0)
            if not res:continue
            result=[]
            for j,line in enumerate(res[1]):
                l,t,r,bt=f.getbbox(line,stroke_width=sw)
                if bt-t>fh+1:break
                result.append((round(x+(w-l-r)/2),round(centers[j]-(t+bt)/2),line))
            if len(result)==n:return result,size
    raise ValueError('文字放不下，请扩大文本框、减少描边或缩短译文。')

def render(im,page,path=FONT):
    out=im.copy(); notes=[]; actual={}
    if page.get('basewipe'):
        from ink import overlay
        mask=overlay({'ink':page['basewipe']},im.size)
        out.paste(mask,(0,0),mask)
    for i,b in enumerate(page['blocks']):
        if b.get('blank'):
            clean(out,b);continue
        if not b['zh'].strip():continue
        try:
            lines,sz=layout(b,im.width,path)
            actual[i]=sz
            if sz<max(10,.011*im.width):notes.append(f'第 {i+1} 框字号偏小')
        except ValueError as exc:
            notes.append(f'第 {i+1} 框未排版 • {exc}');continue
        if b.get('rebuild'):
            x,y,w,h=b.get('bubble',b['rect'])
            # Optional replacement for a broken outline already covered by original lettering.
            clean(out,b)
            scale=3
            layer=Image.new('RGBA',((w+10)*scale,(h+10)*scale))
            ImageDraw.Draw(layer).ellipse((5,5,(w+8)*scale,(h+8)*scale),fill='white',outline='#101014',width=7)
            layer=layer.resize((w+10,h+10),Image.Resampling.LANCZOS)
            out.paste(layer,(x-5,y-5),layer)
        else:clean(out,b)
        x,y,w,h=b['rect']
        tile=out.crop((x,y,x+w,y+h)); d=ImageDraw.Draw(tile)
        for l,t,s in lines:
            d.text((l-x,t-y),s,font=font(str(path),sz),fill=b['color'],stroke_width=b['stroke'],stroke_fill='white')
        out.paste(tile,(x,y))
    return out,notes,actual

def export(im,page,folder,stem,fmt='PNG',path=FONT,whole=False):
    out,notes,_=render(im,page,path)
    if any('未排版' in n for n in notes):raise ValueError(' / '.join(notes))
    from ink import overlay
    handwriting=overlay(page,im.size)
    ext='png' if fmt=='PNG' else 'jpg'
    files=[]
    for j,(a,b) in enumerate([(0,im.height)] if whole else ranges(im,page),1):
        target=Path(folder)/(stem+('_full' if whole else f'_{j:02d}')+'.'+ext)
        count=1
        base=target.stem
        while target.exists():
            count+=1;target=target.with_name(base+f' ({count}).'+ext)
        part=out.crop((0,a,im.width,b))
        if not whole and page.get('protect',True):
            for obj in page['blocks']:
                x,y,w,h=obj['rect']
                if not obj['zh'].strip() or not (y<a<y+h or y<b<y+h):continue
                # Avoid a clipped duplicate of the translated line in the adjacent strip.
                if obj['erase']=='none':continue
                base=im.copy()
                clean(base,obj)
                top=max(y,a);bottom=min(y+h,b)
                if bottom>top:part.paste(base.crop((x,top,x+w,bottom)),(x,top-a))
        if handwriting is not None:
            marks=handwriting.crop((0,a,im.width,b))
            part.paste(marks,(0,0),marks)
        part.save(target,quality=97,subsampling=0)
        files.append(target)
    return files
