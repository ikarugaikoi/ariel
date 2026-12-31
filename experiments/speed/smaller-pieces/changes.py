"""After a step: show the model only the part of the screenshot that it has not seen yet."""
from __future__ import annotations
import io
from functools import lru_cache
import numpy as np
from PIL import Image

CELL = 32          # one cell of the picture, as Qwen sees it


@lru_cache(maxsize=16)
def _pixels(jpeg: bytes):
    with Image.open(io.BytesIO(jpeg)) as im: a = np.asarray(im.convert("RGB"), dtype=np.int16)
    a.flags.writeable = False
    return a


def jpeg(im: Image.Image, quality: int = 88) -> bytes:
    out = io.BytesIO(); im.save(out, "JPEG", quality=quality); return out.getvalue()


def smaller(picture: bytes, edge: int) -> bytes:
    im = Image.open(io.BytesIO(picture)).convert("RGB")
    return picture if im.width <= edge else jpeg(im.resize((edge, round(im.height * edge / im.width)), Image.LANCZOS))


def changed(before: bytes, after: bytes):
    """None: another size. []: the same. Else the box (left, top, right, bottom in pixels, whole cells and one around) and its part of the screen."""
    a, b = _pixels(before), _pixels(after)
    if a.shape != b.shape: return None
    apart = np.abs(a - b).max(axis=2) > 24; h, w = apart.shape
    H, W = -(-h // CELL), -(-w // CELL); full = np.zeros((H * CELL, W * CELL), bool); full[:h, :w] = apart
    cells = full.reshape(H, CELL, W, CELL).sum(axis=(1, 3)) >= 3
    if not cells.any(): return []
    ys, xs = np.where(cells); l, t, r, d = max(0, xs.min() - 1), max(0, ys.min() - 1), min(W, xs.max() + 2), min(H, ys.max() + 2)
    box = (int(l * CELL), int(t * CELL), int(min(w, r * CELL)), int(min(h, d * CELL)))
    return [box, (box[2] - box[0]) * (box[3] - box[1]) / (w * h)]


def crop(picture: bytes, box) -> bytes:
    with Image.open(io.BytesIO(picture)) as im: return jpeg(im.convert("RGB").crop(box))


def show(before: bytes | None, after: bytes, how: str):
    """[(picture or None, words)]: what the model gets for this picture, in order. `how`: whole | edge1280 | same | piece | small960 | large1280 | first960+1280"""
    plain = [(after, "（现在的屏幕）")]
    if before is None or how == "whole": return plain
    if how.startswith("edge"): return [(smaller(after, int(how[4:])), "（现在的屏幕）")]
    what = changed(before, after)
    if what is None: return plain
    if not what: return [(None, "（现在的屏幕：和上一张截图一样，什么都没变，所以不再给图。）")]
    if how == "same": return plain
    box, part = what; im = Image.open(io.BytesIO(after)); w, h = im.size
    l, t, r, d = (round(box[0] / w * 1000), round(box[1] / h * 1000), round(box[2] / w * 1000), round(box[3] / h * 1000))
    if how == "piece":
        if part > .4: return plain
        return [(crop(after, box), f"（现在的屏幕：和上一张截图比，只有上面这一块变了，它在整个屏幕的横 {l} 到 {r}、竖 {t} 到 {d}。别的地方都没变。坐标还是按整个屏幕给。）")]
    if how.startswith("first"):      # first960+1280: small change = the piece, then the whole at 960; big change = the whole at 1280
        small, large = how[5:].split("+")
        if part > .4: return [(smaller(after, int(large)), "（现在的屏幕）")]
        return [(crop(after, box), "（刚才变了的那一块，放大了看，只用来看清楚字。）"), (smaller(after, int(small)), "（现在的整个屏幕。坐标按这张给。）")]
    edge = int(how[5:])
    if part > .4: return plain if how.startswith("small") else [(smaller(after, 1280), "（现在的屏幕）")]
    return [(smaller(after, edge), "（现在的整个屏幕，缩小了。坐标按这张给。）"), (crop(after, box), f"（刚才变了的那一块，放大了看：在整个屏幕的横 {l} 到 {r}、竖 {t} 到 {d}。）")]
