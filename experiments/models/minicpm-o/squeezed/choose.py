"""Fuse the model's screen point with matches of the supplied text."""
from math import hypot


def trusted(pts, text):
    if not pts:
        return False
    score = pts[0][0]
    gap = score - pts[1][0] if len(pts) > 1 else 1.0
    return ((score >= .79 and gap >= .07) or
            (len(text) >= 6 and score >= .70 and gap >= .15))


def choose(text, pts, model):
    """Return a pixel point plus the source of the decision.

    Prefer a unique high-correlation match. With no convincing raster match,
    ask the model to infer context (including non-text controls). Between near
    ties the model can favor a nearby alternative, never pull a point halfway
    across several words.
    """
    x, y = model
    if not pts:
        return x, y, 'screen'
    score, u, v = pts[0][:3]
    if trusted(pts, text):
        return u, v, 'unique'
    if x is None or y is None:
        return u, v, 'fallback'
    if score < .72:
        return x, y, 'screen'
    distances = [(hypot((a-x)/70, (b-y)/25), i) for i,(s,a,b,*_) in enumerate(pts)
                 if s >= score-.06]
    distance, best = min(distances)
    if distance <= 1.0:
        return *pts[best][1:3], 'near' if best else 'agree'
    return u, v, 'correlation'
