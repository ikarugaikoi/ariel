"""Second look at digits in query raster matches, using only fonts and screen pixels."""
from functools import lru_cache
import cv2
import numpy as np
from glyph import _render, _FILES

_DIGITS = '0123456789'
_raster = lru_cache(maxsize=768)(_render)


def _feature(ink):
    """Remove the empty margin and normalize size without discarding aspect ratio."""
    x, y, w, h = cv2.boundingRect((ink > ink.max() * .27).astype('uint8'))
    if not w or not h:
        return np.zeros(180, np.float32), 0., 0
    patch = cv2.resize(ink[y:y+h, x:x+w].astype(np.float32), (12, 15))
    patch -= patch.mean()
    return patch.ravel()/max(.001, np.linalg.norm(patch)), w/h, h


@lru_cache(maxsize=1)
def _templates():
    """Build the ten digits in local fonts once, on the first numeric query."""
    vectors, widths, heights = [], [], []
    for font in ('', '*', 'HelveticaNeue', 'LucidaGrande', 'Verdana',
                 'TimesNewRomanPSMT', 'Menlo', *_FILES):
        for px in (*range(9, 21), 22, 24, 28, 32):
            atlas = [_raster(d, font, px) for d in _DIGITS]
            if any(a is None for a in atlas):
                continue
            for a in atlas:
                v, w, h = _feature(a)
                vectors.append(v)
                widths.append(w)
                heights.append(h)
    return np.stack(vectors), np.array(widths), np.array(heights)


def _isolated(ink):
    v, r, h = _feature(ink)
    images, aspect, height = _templates()
    scores = np.sum(images*v, axis=1) - .23*abs(aspect-r) - .008*abs(height-h)
    return scores.reshape(-1, 10).max(0)


def _margin(scores, target):
    return float(scores[target]) - max(v for i,v in enumerate(scores) if i != target)


def _whole(img, x, y, font, px, text, i):
    scores = []
    for digit in _DIGITS:
        raster = _raster(text[:i]+digit+text[i+1:], font, px)
        value = 0.
        if raster is not None:
            h,w = raster.shape
            x1, y1 = max(0,round(x-w/2)-3), max(0,round(y-h/2)-2)
            patch = img[y1:y1+h+4, x1:x1+w+6]
            if patch.shape[0] >= h and patch.shape[1] >= w:
                r = cv2.matchTemplate(patch, raster, cv2.TM_CCOEFF_NORMED)
                value = float(np.abs(r).max())
        scores.append(value)
    return _margin(scores,int(text[i]))


def _adjust(page, pt):
    """Check the weakest numeral once in context and once as an isolated shape."""
    _, x, y, font, px, text, *_ = pt
    if not any(c in _DIGITS for c in text):
        return 0.
    x -= page.left
    q = _raster(text, font, px)
    if q is None:
        return 0.
    h,w = q.shape
    pad = round(px*.95)
    l,t = max(0, round(x-w/2)-pad), max(0, round(y-h/2))
    img = page.img[t:t+h, l:l+w+2*pad]
    if img.shape[0] < h or img.shape[1] < w:
        return 0.
    ncc = cv2.matchTemplate(img, q, cv2.TM_CCOEFF_NORMED)[0]
    dx = np.argmax(np.abs(ncc))
    ink = img.astype(np.float32) * np.sign(ncc[dx])
    ink = np.maximum(0, ink - np.percentile(ink, 20))
    mask = ink.max(0) > .24*np.percentile(ink, 99)
    bounds = np.diff(np.r_[False, mask, False].astype('int8'))
    runs = list(zip(np.where(bounds==1)[0], np.where(bounds==-1)[0]))
    if not runs:
        return 0.
    whole, single = [], []
    for i,c in enumerate(text):
        if c not in _DIGITS:
            continue
        whole.append(_whole(page.img, x, y, font, px, text, i))
        glyph = _raster(c, font, px)
        prefix = _raster(text[:i+1], font, px)
        if glyph is None or prefix is None:
            continue
        cw = glyph.shape[1]-4
        mid = dx + prefix.shape[1]-2-cw/2
        a,b = min(runs,key=lambda pair: abs((pair[0]+pair[1])/2-mid))
        if b-a > 1.45*cw:
            a,b = max(a,round(mid-cw/2)), min(b,round(mid+cw/2))
        if b > a:
            single.append(_margin(_isolated(ink[:,a:b]), int(c)))
    # Changing one digit affects less of a longer label.
    delta = .3*len(text)*min(whole, default=0) + .7*min(single, default=0)
    if pt[6] >= .80 and min(whole, default=0) > 0:
        # Adjacent ink can confuse segmentation even on a strong exact match.
        delta = max(0., delta)
    return float(max(-.20,min(delta,.11)))


def rerank(page, text, pts):
    """Return glyph-style candidates sorted by adjusted score. No model calls."""
    if not pts or not any(c in _DIGITS for c in text):
        return pts
    if not any(any(c in _DIGITS for c in p[5]) for p in pts):
        return pts
    out = []
    for p in pts:
        # A clipped prefix cannot confirm a number beyond its last character.
        delta = _adjust(page,p) if any(c in _DIGITS for c in p[5]) else -.15
        out.append((round(p[0]+delta,5), *p[1:]))
    return sorted(out, key=lambda p:-p[0])
