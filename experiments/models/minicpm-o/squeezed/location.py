"""Optional model-only decision from a selected region and MiniCPM point estimates."""
import math
import numpy as np


def separation(capture, raw, size=(1920,1080)):
    """Distance in image cells between a greedy point and its last-query attention peak."""
    if capture is None or raw[0] is None:
        return None
    h,w = map(int,capture['geometry'][:2])
    cells = capture['timeline'][11,:,:h*w].mean(axis=0)
    if cells.size != h*w or not np.isfinite(cells).all() or cells.max() <= 0:
        return None
    y,x = divmod(int(cells.argmax()),w)
    return math.hypot(raw[0]*w/size[0] - (x+.5), raw[1]*h/size[1] - (y+.5))


def rank(stage):
    """When observations are incomplete use just the available local confidence."""
    return (stage.get('confidence') or 0.) / (1. + (stage.get('separation') or 0.))


def resolve(stages, crop=None, *, fallback=True, recenter=True):
    """A declined region can fall back to the more reliable direct view.
    Within a selected row we can preserve the horizontal location inferred by the model.
    """
    valid = [s for s in stages if s.get('acknowledged') and s['point'][0] is not None]
    best = max(reversed(valid),key=rank)['point'] if valid else (None,None)
    if crop is None:
        return best if fallback or not valid else valid[-1]['point']
    _,x,y,w,h = crop
    if recenter and best[0] is not None and abs(best[0]-x)<=w/2 and abs(best[1]-y)<=h/2:
        x = best[0]
    return x,y
