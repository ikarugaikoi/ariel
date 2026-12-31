"""Fuse MiniCPM click coordinates, local digit support and image attention.

This module only looks at model outputs. The optional larger JPEG is a full
frame resize. No pixel or query comparison is used for choosing coordinates.
"""
import base64
import io
import math
from functools import lru_cache

import numpy as np
from PIL import Image
from refine import refine


@lru_cache(maxsize=2)
def large_frame(path):
    """Supply enough input pixels to request a 5 by 3 slice grid on a 16:9 screen."""
    with Image.open(path) as source:
        image = source.convert('RGB')
    size = image.size
    scale = math.sqrt(15 * 448**2 / (size[0] * size[1]))
    image = image.resize(tuple(round(n * scale) for n in size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, 'JPEG', quality=96, subsampling=0)
    return base64.b64encode(buf.getvalue()).decode(), size


def _point(value):
    if value is None:
        return None
    try:
        xy = np.asarray(value, dtype=float)
    except (ValueError, TypeError):
        return None
    if xy.shape == (2,) and np.isfinite(xy).all():
        return xy
    return None


def _estimate(stage, size):
    if not stage.get('acknowledged'):
        return None
    raw = _point(stage.get('raw'))
    if raw is None:
        return None
    ev = _point(stage.get('point', stage.get('refined')))
    mass = stage.get('confidence')
    if ev is None or mass is None:
        calls = stage.get('calls') or []
        value = stage.get('value')
        if value is None and calls:
            value = (calls[0].get('arguments') or {}).get('point')
        lines = stage.get('decimals') or stage.get('decimal') or []
        estimate = refine(value, lines)
        if estimate is not None:
            ev = np.asarray(estimate[:2]) * size / 1000.
            mass = estimate[2]
    if mass is None or not math.isfinite(mass) or not 0 <= mass <= 1.000001:
        mass = 0.
    return (raw if ev is None else ev), float(mass)


def _field(capture):
    if capture is None:
        return None
    try:
        h, w, rows, cols = map(int, capture['geometry'])
        if min(h, w, rows, cols) < 1 or h % rows or w % cols:
            return None
        # Six content positions before the fixed suffix of the typed click.
        # The last four positions include boilerplate, with the closing mark
        # included once to exploit the representation of the complete label.
        q = np.asarray(capture['timeline'], dtype='f4')
        if q.ndim != 3 or q.shape[0] < 16 or q.shape[2] < h*w:
            return None
        z = q[:, :, :h*w].mean(1)[7:13].mean(0)
        total = float(z.sum())
        if not np.isfinite(total) or total <= 0. or np.any(z < 0.):
            return None
        return (z / total).reshape(h, w), rows, cols
    except (KeyError, ValueError, TypeError, IndexError):
        return None


def _bilinear(a, x, y, size):
    h, w = a.shape
    i = (x*w/size[0] - .5).clip(0., w-1.)
    j = (y*h/size[1] - .5).clip(0., h-1.)
    ix, iy = np.floor(i).astype(int), np.floor(j).astype(int)
    nx, ny = np.ceil(i).astype(int), np.ceil(j).astype(int)
    dx, dy = i - ix, j - iy
    return ((1-dy) * ((1-dx)*a[iy,ix] + dx*a[iy,nx])
            + dy * ((1-dx)*a[ny,ix] + dx*a[ny,nx]))


def _peaks(field, size, count):
    h, w = field.shape
    work = field.copy()
    yy, xx = np.indices((h, w), dtype='f4')
    ans = []
    for _ in range(count):
        r, c = divmod(int(work.argmax()), w)
        if work[r,c] <= 0:
            break
        # Locate the high point within the 3 by 3 neighborhood.
        local = field * ((abs(yy-r) <= 1) & (abs(xx-c) <= 1))
        local /= local.sum() + 1e-25
        x = (c + .5 + float((local * (xx-c)).sum())) * size[0] / w
        y = (r + .5 + float((local * (yy-r)).sum())) * size[1] / h
        ans.append((float(work[r,c] / field.max()), float(x), float(y)))
        # Suppress a neighborhood of roughly one source cell.
        work[((yy-r)/2)**2 + ((xx-c)/2.5)**2 <= 1.] = 0
    return ans


def _edge(value, center, count, span):
    # When a large grid is read as one tile shorter, normalized coordinates
    # are measured from either outer edge. Choose by independent attention.
    shrink = value * (1. - 1./count)
    return min((value, shrink, span/count + shrink), key=lambda x:abs(center-x))


def resolve(stages, captures, size=(1920,1080), limit=8):
    """Return a fused point, ranking confidence, normalized map and alternative points.

    stages and captures are parallel sequences in any consistent order. Each
    stage needs acknowledged=True and raw=(x,y) in original screen pixels.
    Prefer point=(x,y) and confidence from the local decimal estimator, or
    supply the model's calls and decimals. A missing capture may be None.
    Confidence ranks geometric agreement and digit support. It is uncalibrated.
    """
    size = np.asarray(size, dtype=float)
    if size.shape != (2,) or not np.isfinite(size).all() or np.any(size < 1):
        raise ValueError('invalid screen size')
    if len(stages) != len(captures):
        raise ValueError('expected one capture slot per stage')
    result = dict(point=(None,None), confidence=0., map=None, peaks=[],
                  aligned=[], unwarped=[], weights=[], indices=[])
    fallback, views = [], []
    for i, (stage, capture) in enumerate(zip(stages, captures)):
        estimate = _estimate(stage, size)
        if estimate is None:
            continue
        fallback.append(estimate)
        parsed = _field(capture)
        if parsed is not None:
            a, rows, cols = parsed
            cell = size / np.array(a.shape[::-1])
            views.append((a, rows, cols, cell, *estimate))
            result['indices'].append(i)

    def bounded(point):
        return tuple(map(float, np.clip(point, 0., size-1.)))

    if not views:
        if fallback:
            result['point'] = bounded(max(fallback, key=lambda p:p[1])[0])
        return result

    # Express each map as density relative to uniform. An additive uniform
    # component keeps a weak view from vetoing another view's strong peak.
    cells = np.stack([v[3] for v in views])
    w,h = np.rint(size / cells.min(axis=0) * 2).astype(int)
    xs = (np.arange(w)+.5) * size[0] / w
    ys = (np.arange(h)+.5) * size[1] / h
    maps = [_bilinear(a*a.size, xs[None], ys[:,None], size) for a,*_ in views]
    joint = np.expm1(np.log1p(maps).mean(axis=0))
    result['map'] = (joint/joint.max()).astype('f4')
    peaks = _peaks(joint, size, max(1,limit))
    result['peaks'] = peaks[:max(0,limit)]
    center = np.array(peaks[0][1:])
    supported = any(v[-1] > 0. for v in views)
    aligned, weight = [], []
    for _, rows, cols, cell, (x,y), mass in views:
        if cols > 4:
            x = _edge(x, center[0], cols, size[0])
        if rows > 3:
            y = _edge(y, center[1], rows, size[1])
        tile = size[0] / cols
        shifted = x + tile * round((center[0]-x) / tile)
        # The vertical estimate already resolves individual lines. Keep it.
        aligned.append([(center[0]+shifted)/2, y])
        dist = np.linalg.norm((center-[x,y])/cell)
        weight.append(float((mass if supported else 1.)/(1.+dist)))
        result['unwarped'].append(bounded((x,y)))

    # Choose a mode separately along each axis, then downweight outliers
    # continuously. Horizontal support spans one cell, vertical support one
    # percent of the screen, matching the decimal estimator's local window.
    points = np.array(aligned)
    scale = cells.mean(axis=0)
    scale[1] = size[1]/100.
    d = (points[:,None,:]-points[None,:,:]) / scale
    support = np.array(weight)[None,:,None]/(1.+d*d)
    best = support.sum(axis=1).argmax(axis=0)
    wgt = np.stack([support[best[a],:,a] for a in range(2)], axis=1)
    totals = wgt.sum(axis=0)
    pooled = (wgt*points).sum(axis=0) / totals
    result.update(point=bounded(pooled), weights=weight,
                  aligned=[bounded(xy) for xy in points],
                  confidence=float(np.sqrt(totals.prod())/len(views)) if supported else 0.)
    return result
