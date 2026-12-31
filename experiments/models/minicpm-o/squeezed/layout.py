"""Query-independent page layout. All requests see the same partition.

No templates, OCR, vocabulary, colors of links, or symbol matching. The only
input is one page. Provide possible crop boundaries by grouping nearby edges.
"""
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image

cv2.ocl.setUseOpenCL(False)
cv2.setNumThreads(2)

@lru_cache(maxsize=4)
def dimensions(file):
    with Image.open(file) as img:
        return img.size

@lru_cache(maxsize=4)
def regions(file):
    img=cv2.imread(str(file),0)
    if img is None: raise FileNotFoundError(file)
    active=(cv2.morphologyEx(img,cv2.MORPH_GRADIENT,np.ones((3,3),'u1'))>46).astype('u1')
    for footprint in [(1,55),(45,1)]:
        active-=cv2.morphologyEx(active,cv2.MORPH_OPEN,np.ones(footprint,'u1'))
    out=[]
    for kernel in [7,3,13]:
        tmp=cv2.dilate(active,np.ones((2,kernel),'u1'))
        _,_,st,_=cv2.connectedComponentsWithStats(tmp,8,cv2.CV_32S)
        for l,t,w,h,n in st:
            l,t,w,h=int(l+kernel//2),int(t+1),int(w+1-kernel),int(h-1)
            if 6<=h<=49 and 9<=w<=640:
                x,y=round(l+w/2),round(t+h/2)
                out.append((x,y,w,h,kernel))
    return np.array(out,dtype='f').reshape((-1,5))

def proposals(file,points,limit=8,attention=None):
    rows=regions(file)
    if not len(rows):return []
    x,y,w,h,k=rows.T
    base=np.where(k==7,1.,np.where(k==3,.81,.72))
    # Rank only by proximity to one or more MODEL predictions, including
    # optional model attention at each crop. Query characters never enter.
    score=np.zeros_like(x)
    for u,v in points:
        if u is None:continue
        dx=np.maximum(abs(x-u)-np.minimum(44,w/3),0)/64
        dy=np.maximum(abs(y-v)-np.minimum(9,h/3),0)/25
        score+=(1+.001*np.minimum(w,60))/(1+dx**2+dy**2)
    if attention is not None:
        peak=attention/(attention.max()+1e-15)
        width,height=dimensions(file)
        weights=cv2.resize(peak,(width,height),interpolation=cv2.INTER_LINEAR)
        vals=[weights[min(height-1,int(b)), max(0,int(a-c/2)):min(width,int(a+c/2))].max()
              for a,b,c in zip(x,y,w)]
        score+=np.array(vals)*max(1,len(points))*.93
    score*=base
    res=[]
    for j in np.argsort(-score):
        u,v,a,b=map(int,rows[j][:4])
        if any(abs(py-v)<8 and abs(px-u)<=min(65,max(12,(a+pw)*.185)) for _,px,py,pw,ph in res):continue
        res.append((round(float(score[j]),4),u,v,a,b))
        if len(res)==limit:break
    return res
