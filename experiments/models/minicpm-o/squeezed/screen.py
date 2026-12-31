"""Ground an acknowledged display request using only MiniCPM decisions.

Image processing proposes query-independent regions. Only model positions,
attention, and an optional model reading of numbered crops place the click.
"""
import base64
import io
import math
import os
from pathlib import Path
import random
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageDraw

import activations
import multiview
import runtime
import sheet
import vision
from client import decide, jpg
from layout import proposals
from location import separation
from refine import refine

def enlarge(path, regions):
    """Scale each proposed region independently, keeping aspect and source pixels."""
    src = sheet.shot(path)
    canvas = Image.new('RGB',(896,896),(240,244,247))
    pen = ImageDraw.Draw(canvas)
    for j,(_,x,y,w,h) in enumerate(regions):
        rh = max(11,min(33,round(h*.65)+2))
        rw = min(188,max(38,w//2+6))
        strip = src.crop((x-rw,y-rh,x+rw,y+rh))
        scale = min(100/strip.height,776/strip.width)
        strip = strip.resize((round(strip.width*scale),round(strip.height*scale)),Image.Resampling.LANCZOS)
        mid = 56+j*112
        pen.rounded_rectangle((10,mid-42,83,mid+42),radius=10,fill='#172c49')
        pen.text((46,mid),str(j+1),'white',anchor='mm',font=sheet.FONT)
        canvas.paste(strip,(488-strip.width//2,mid-strip.height//2))
    buf = io.BytesIO()
    canvas.save(buf,'JPEG',quality=96,subsampling=0)
    return base64.b64encode(buf.getvalue()).decode()


CLIPPED = ('你在核对屏幕上的按钮或文件名。每个编号旁是一幅放大的原图。'
   '在每行中央查找用户指定的名称。文字可能因为控件太窄，只显示开头、结尾，或以省略号截断。'
   '这种情况只要可见的文字全部符合而且足以区分，也算正确。忽略大小写，但数字、拼写和方向必须正确。'
   '优先选完整匹配。如果没有足够证据，选0。只调用一次 pick。')


async def choose(path,text,regions,*,clipped=False):
    if not regions:
        return None,{}
    order = list(range(len(regions)))
    random.Random(text).shuffle(order)
    image = enlarge(path,[regions[i] for i in order])
    runtime.clear()
    call,state = await decide(image,5,'请查找文字 “'+text+'”，选出正确编号。',CLIPPED if clipped else sheet.P,sheet.T)
    state['order'] = order
    state['decimal'] = [' '.join([str(int(t)-15)]+digits) for t,p,*digits in runtime.read()
                        if len(digits)==10]
    n = (call.get('arguments') or {}).get('id')
    if type(n) is not int or not 0<n<=len(order):
        return None,state
    return order[n-1],state


async def read(path,text,cap):
    started=monotonic()
    runtime.clear()
    target=os.getenv('ATTN_CAPTURE')
    if target:Path(target).write_bytes(b'')
    image,size=multiview.large_frame(path) if cap==15 else jpg(path)
    call,state=await decide(image,cap,f'用户打字说：点一下“{text}”。',vision.PROMPT,vision.TOOLS)
    raw=point=vision.parse(call,size)
    mass=None
    if point[0] is not None:
        decimal=[' '.join([str(int(t)-15)]+d) for t,p,*d in runtime.read() if len(d)==10]
        value=refine(call['arguments']['point'],decimal)
        if value:
            point=tuple(min(limit-1,x*limit/1000) for x,limit in zip(value,size))
            mass=float(value[2])
    capture=None
    if target:
        try: capture=activations.capture(rows=2 if cap==9 else 3,cols=5 if cap==15 else 4)
        except (OSError,IndexError,ValueError):pass
    state.update(raw=raw,point=point,confidence=mass,separation=separation(capture,raw,size),
                 cap=cap,attention=capture is not None,wall=monotonic()-started)
    return state,capture

def shortlist(path,prior):
    if prior['point'][0] is None:return []
    points=[prior['point']]+prior['unwarped']
    return proposals(path,points,8,prior['map'])

def marked(best,region):
    x,y=best
    _,u,v,w,h=region
    return (x if abs(x-u)<=w/2 and abs(y-v)<=h/2 else u),v

def native_regions(path,stages,captures):
    """Use only the native detail grids for this set of alternatives."""
    points=[s['point'] for s in stages[:2] if s['point'][0] is not None]
    if not points:return []
    fields=[]
    for raw in captures[:2]:
        if raw is None:continue
        h,w=map(int,raw['geometry'][:2])
        a=raw['timeline'][10:12,:,:h*w].mean(axis=(0,1)).reshape(h,w)
        if np.isfinite(a).all() and a.max()>0:
            fields.append(cv2.resize(a/a.max(),(32,24),interpolation=cv2.INTER_LINEAR))
    return proposals(path,points,8,np.mean(fields,axis=0) if fields else None)


def converged(stages,prior,regions,size):
    """Both local decimal neighborhoods carry a majority of digit mass.

    Also require an attention peak within one cell and either common region
    membership or independent readings less than a quarter cell apart.
    """
    if len(prior['indices'])!=2 or not prior['peaks']:return False
    if any((s['confidence'] or 0)<.5 for s in stages):return False
    a,b=(s['point'] for s in stages)
    p=prior['point']
    step=size[0]/32
    if math.dist(p,prior['peaks'][0][1:])>step:return False
    if math.dist(a,b)<=step/4:return True
    return any(all(abs(x-u)<=w/2 and abs(y-v)<=h/2 for x,y in (a,b,p))
               for _,u,v,w,h in regions)


async def predict(path,text,mode='model'):
    started=monotonic()
    if not text.strip():
        return dict(x=None,y=None,ms=[],error='empty_target'),{}
    stages=[];captures=[]
    size=sheet.shot(path).size
    for cap in (9,12):
        state,att=await read(path,text,cap)
        stages.append(state);captures.append(att)
    two=multiview.resolve(stages,captures,size)
    crops=native_regions(path,stages,captures)
    agree=converged(stages,two,crops,size)
    if agree:
        prior=two
    else:
        state,att=await read(path,text,15)
        stages.append(state);captures.append(att)
        prior=multiview.resolve(stages,captures,size)
        if not crops:crops=shortlist(path,prior)
    # If both views aim at whitespace, inspect their candidate regions as well.
    u,v=prior['point']
    supported=u is not None and any(abs(u-x)<=w/2 and abs(v-y)<=h/2 for _,x,y,w,h in crops)
    early=agree and (supported or not crops)
    idx,selector,second=None,{},{}
    if not early and crops:
        idx,selector=await choose(path,text,crops)
        if idx is None:
            idx,second=await choose(path,text,crops,clipped=True)
    x,y=point=prior['point']
    if idx is not None and x is not None:x,y=marked(point,crops[idx])
    prior.pop('map',None)
    ms=[value for state in stages+[selector,second] for value in state.get('ms',[])]
    detail=dict(stages=stages,prior=prior,pick=idx,crops=crops,read=selector,
                converged=early,agreed=agree,elision=second,wall=monotonic()-started)
    return dict(x=x,y=y,ms=ms,error=None if x is not None else 'no_valid_point'),detail
