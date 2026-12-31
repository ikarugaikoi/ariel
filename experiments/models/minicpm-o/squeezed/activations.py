"""Parse a single fresh FC prefill and optional coordinate activations from light.patch.

Requires the request in the first frame of an independent single-image session, UB=512.
The overview has 66 tokens for a native 16:9 screen. Physical KV order is checked
within the retained suffix and spatial positions are checked at each available cell.
"""
import os
from pathlib import Path
import numpy as np

def records(path):
    with Path(path).open('rb') as f:
        while (h:=np.fromfile(f,'<i4',6)).size:
            magic,nseq,npos,nkv,nt,txt=map(int,h)
            if (magic!=0x11117777 or not 1<=nseq<=2048 or npos!=4 or not 1<=nt<=16
                or not 1<=nkv<=16384 or txt not in (0,1)):
                raise ValueError('unexpected attention header')
            kv=np.fromfile(f,'<i8',nseq)
            pos=np.fromfile(f,'<i4',nseq*npos).reshape(npos,nseq)
            ids=np.fromfile(f,'<i4',nseq) if txt else None
            raw=np.fromfile(f,'<f4',10*16*nt*nkv).reshape(10,16,nt,nkv)
            yield kv,pos,ids,raw

def locate_cells(kv,pos,rows,cols,thumbnail=66):
    if not (np.diff(kv)==1).all(): raise ValueError('nonlinear KV layout')
    same=np.flatnonzero(pos[0,1:]==pos[0,:-1])
    if not same.size: raise ValueError('missing canvas tail')
    last=int(same[-1])+1
    base=pos[0,last]
    h,w=map(int,pos[1:3,last]-base+1)
    if not (1<=h<=128 and 1<=w<=128 and h%rows==w%cols==0):
        raise ValueError(f'unexpected canvas {h}x{w} for {rows}x{cols} tiles')
    n=rows*cols
    tok=h*w//n
    start=kv[last]+1-(n*(tok+2)+rows-1)
    k=np.arange(n)[:,None]
    detail=start+k*(tok+2)+1+np.arange(tok)[None,:]+k//cols
    grid=detail.reshape(rows,cols,h//rows,w//cols).transpose(0,2,1,3).reshape(h,w)
    mask=grid>=kv[0]
    rel=grid[mask]-kv[0]
    if start-thumbnail-2<0 or not (pos[1:3,rel]-base==np.stack(np.nonzero(mask))).all():
        raise ValueError('geometric mismatch')
    return np.r_[grid.ravel(),start-thumbnail-1+np.arange(thumbnail)],np.array([h,w,rows,cols])

def probs(raw,kv,cells):
    scores=raw.transpose(2,0,1,3).copy() / 16
    if cells.min()<0 or cells.max()>=kv[-len(scores)] or kv[-1]>=scores.shape[-1]:
        raise ValueError('invalid canvas bounds')
    for j,idx in enumerate(kv[-len(scores):]): scores[j,:,:,idx+1:]=-np.inf
    scores-=scores.max(-1,keepdims=True)
    np.exp(scores,out=scores)
    scores/=scores.sum(-1,keepdims=True)
    return scores[...,cells]

def capture(path=None,rows=2,cols=4,thumbnail=66):
    """Returns normalized activations for peaks.heatmap, and no target coordinates from outside the model."""
    rec=records(path or os.environ['ATTN_CAPTURE'])
    first=next(rec,None)
    if not first: raise ValueError('empty attention capture')
    kv,pos,ids,raw=first
    if ids is not None or raw.shape[2]!=16: raise ValueError('missing prefill')
    cells,geometry=locate_cells(kv,pos,rows,cols,thumbnail)
    prm=probs(raw,kv,cells)
    x=y=None
    for kv,pos,ids,raw in rec:
        if ids is not None and ids[0]==731 and x is None:x=probs(raw,kv,cells)[0]
        if ids is not None and ids[0]==11 and x is not None:
            y=probs(raw,kv,cells)[0]
            break
    last=prm[10:12].mean(0)
    has_digits=x is not None and y is not None
    if x is None:x=last
    if y is None:y=x
    timeline=np.stack([*prm.mean(2),x.mean(1),y.mean(1)])
    pre=np.stack([prm[7:12].mean(0),prm[12:].mean(0),last])
    return dict(geometry=geometry,timeline=timeline,pre_maps=np.log(pre+1e-30),
                boundary_indices=np.array([16,17]),digits=has_digits)
