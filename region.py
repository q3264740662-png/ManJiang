"""Local single-bubble OCR. Coordinates are always in original image pixels."""
import re, math
from functools import lru_cache
import numpy as np
import cv2 as cv
import engine as E

@lru_cache(1)
def reader(lang):
    return E.Reader(lang)

def _bands(gray):
    """Recover individual rows from foreground components even if DB found nothing."""
    h,w=gray.shape
    if np.percentile(gray,85)<115:gray=255-gray
    base=float(np.percentile(gray,88))
    shade=base-gray.astype('float32')
    contrast=float(np.percentile(shade,99.5))
    if contrast<9:return []
    mask=(shade>max(6,min(78,contrast*.26))).astype('uint8')
    n,ids,stats,_=cv.connectedComponentsWithStats(mask)
    valid=np.zeros(n,'uint8')
    for i,(x,y,a,b,area) in enumerate(stats[1:],1):
        if a>.92*w or (b>.56*h and a>.45*w) or b>.91*h or area<4:continue
        if (x==0 or y==0 or x+a==w or y+b==h) and (a>.35*w or b>.35*h):continue
        valid[i]=1
    ink=valid[ids]
    lines=(ink.sum(1)>=max(2,w*.009)).astype('uint8')
    lines=cv.morphologyEx(lines[:,None],cv.MORPH_CLOSE,np.ones((3,1),'uint8'))[:,0]
    edges=np.flatnonzero(np.diff(np.r_[0,lines,0].astype('int32'))).reshape(-1,2)
    hits=[]
    for top,end in edges:
        cols=ink[top:end].sum(0).nonzero()[0]
        if not len(cols) or end-top<5 or cols[-1]-cols[0]<4:continue
        m=max(2,round((end-top)*.15))
        hits.append(E.box(cols[0]-m,top-m,cols[-1]+1+m,end+m,w,h))
    if len(hits)>1:
        typical=np.median([d for _,_,_,d in hits])
        hits=[r for r in hits if r[3]>=.43*typical and r[2]>.19*typical]
    return hits

def _order(rects):
    # DB occasionally returns separate words on the same baseline.
    merged=[]
    for r in sorted(rects,key=lambda b:(b[1]+b[3]/2,b[0])):
        x,y,w,h=r
        if merged:
            a,b,u,v=merged[-1]
            if abs(y+h/2-b-v/2)<.39*max(h,v) and min(h,v)>.4*max(h,v):
                merged[-1]=E.union([r,merged[-1]])
                continue
        merged.append(r)
    return merged

def _read(ocr,a):
    if a.size==0:return '',0
    gray=cv.cvtColor(a,cv.COLOR_BGR2GRAY)
    lo,hi=np.percentile(gray,[2,95])
    if hi-lo<7:lo,hi=int(gray.min()),int(gray.max())
    if hi-lo<7:return '',0
    stretch=np.clip((gray.astype('float32')-lo)*(255/max(1.,hi-lo)),0,255).astype('uint8')
    if np.median(stretch)<105:stretch=255-stretch
    variants=[a,cv.cvtColor(stretch,cv.COLOR_GRAY2BGR)]
    best=('',0);weight=0.
    for v in variants:
        text,conf=ocr.read(v)
        if not text:continue
        meaningful=sum(c.isalnum() for c in text)
        if not meaningful and not re.fullmatch(r'[?!？！…。.]{1,6}',text):continue
        val=conf*(.74+.26*min(1,meaningful/4))
        if val>weight:best=(text,conf);weight=val
        if val>.975:break
    return best

def scan(im,rect,lang='en',ocr=None):
    x,y,w,h=map(int,rect)
    if min(w,h)<6 or x<0 or y<0 or x+w>im.width or y+h>im.height:raise ValueError('请在图片内选中完整的一段文字。')
    rgb=np.array(im.crop((x,y,x+w,y+h)))
    empty=E.block(rect.copy(),shape='rect')
    if int(rgb.max())-int(rgb.min())<7:return empty,0.
    ocr=ocr or reader(lang)
    s=min(4.,1120/max(w,h))
    raw=cv.cvtColor(rgb,cv.COLOR_RGB2BGR)
    raw=cv.resize(raw,(max(12,round(w*s)),max(12,round(h*s))),interpolation=cv.INTER_CUBIC)
    H,W=raw.shape[:2]
    gray=cv.cvtColor(raw,cv.COLOR_BGR2GRAY)
    if gray.std()<1.8:return empty,0.
    strokes=_bands(gray)
    margin=24
    edge=round(float(np.median(gray)))
    expanded=cv.copyMakeBorder(raw,margin,margin,margin,margin,cv.BORDER_CONSTANT,value=(edge,)*3)
    hits=[]
    for l,t,u,v in ocr.detect(expanded):
        r=E.box(l-margin,t-margin,l+u-margin,t+v-margin,W,H)
        if min(r[2:])>=5:hits.append(r)
    hits=_order(hits)
    # Compare detector and independent projection passes. A short line can be
    # passed straight to the recognizer even with zero detection candidates.
    options=[hits,strokes]
    if max(len(hits),len(strokes))<2:options.append([[0,0,W,H]])
    best=[];maxscore=0;conf=0;cache={}
    for rows in options:
        chosen=[]
        if len(rows)>80:continue
        for l,t,u,v in rows:
            k=tuple(map(int,[l,t,u,v]))
            if k not in cache:cache[k]=_read(ocr,raw[t:t+v,l:l+u])
            text,q=cache[k]
            if q<.31:continue
            local=E.box(l*w/W,t*h/H,(l+u)*w/W,(t+v)*h/H,w,h)
            chosen.append((local,text,q))
        if not chosen:continue
        size=sum(len(z.strip()) for _,z,_ in chosen)
        mean=sum(len(z.strip())*q for _,z,q in chosen)/max(1,size)
        score=mean*math.log(2+size)**.65
        if score>maxscore:best=chosen;conf=float(mean);maxscore=score
    if not best:return empty,0.
    # Reuse group()'s spelling cleanup and ink-color estimator, keeping the
    # user's selected bounds for lettering rather than the detector's crop.
    blocks=E.group(rgb,[(r,z) for r,z,q in best],lang)
    src=('' if lang=='ja' else ' ').join(b['src'] for b in blocks)
    if len(blocks)>1:
        src=('' if lang=='ja' else ' ').join(t for _,t,_ in best)
    areas=[[x+a,y+b,u,v] for (a,b,u,v),_,_ in best]
    col=max(blocks,key=lambda b:len(b['src']))['color']
    obj=E.block(rect.copy(),src=src,color=col,shape='rect',areas=areas)
    obj['lang']=lang
    obj['manual']=True
    return obj,conf

def overlaps(a,b):
    x,y,w,h=a;l,t,u,v=b
    inter=max(0,min(x+w,l+u)-max(x,l))*max(0,min(y+h,t+v)-max(y,t))
    return inter/max(1,w*h+u*v-inter)
