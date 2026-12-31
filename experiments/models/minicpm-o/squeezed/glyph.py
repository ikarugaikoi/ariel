"""Find a supplied string by rendering it in common typefaces and measuring pixel matches.

Only the query is typeset. No text is extracted from any screen. The search uses
CPU CoreText bitmap drawing and OpenCV on ordinary numpy arrays, with a secondary
FreeType pass for uncertain matches. Build the native drawing helper once with
clang -O3 -dynamiclib -framework CoreText -framework CoreGraphics -framework CoreFoundation -o glyphs.dylib glyph.c
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import ImageFont


cv2.ocl.setUseOpenCL(False)
cv2.setNumThreads(1)
# Independent styles can share read-only pixels. Process completed results
# in submission order to preserve all confidence thresholds and tie breaks.
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="glyph")

# An empty name selects the system face. A trailing star requests a bold weight.
_LATIN = ('', '*', 'HelveticaNeue', 'HelveticaNeue*', 'LucidaGrande', 'Helvetica',
          'Verdana', 'LucidaGrande*', 'TimesNewRomanPSMT', 'Menlo')
_CJK = ('PingFangSC-Regular', 'PingFangSC-Semibold', 'HiraginoSans-W3',
        'HiraginoSans-W6', 'STHeitiTC-Light', 'STHeitiTC-Medium')
_FILES = ('@Helvetica.ttc', '@SFNS.ttf', '@Supplemental/Arial.ttf',
          '@Supplemental/Arial Bold.ttf', '@Supplemental/Verdana.ttf',
          '@Supplemental/Trebuchet MS.ttf', '@Supplemental/Georgia.ttf',
          '@Supplemental/Times New Roman.ttf', '@Menlo.ttc')
_COMMON = (14, 16, 13, 12, 15)
_SIZES = _COMMON + (11, 10, 18, 17, 19, 20)
_LARGE = (21, 22, 23, 24, 25, 26, 28, 30, 32, 36, 40, 44, 48)

_native = ct.CDLL(str(Path(__file__).resolve().with_name('glyphs.dylib')))
_draw = _native.render_query_text
_draw.argtypes = [ct.c_char_p, ct.c_char_p, ct.c_double, ct.c_int, ct.c_double,
                  ct.c_int, ct.c_int, ct.c_void_p]
_draw.restype = ct.c_double


@lru_cache(maxsize=144)
def _font(face, size):
    return ImageFont.truetype('/System/Library/Fonts/' + face[1:], size=size)


def _render(text, face, size):
    if face.startswith('@'):
        try:
            mask = _font(face, size).getmask(text, 'L')
        except (OSError, ValueError):
            return None
        a = np.frombuffer(bytes(mask), np.uint8).reshape(mask.size[::-1])
    else:
        height, width = size * 2 + 4, int(size * 1.5 * len(text)) + 20
        a = np.zeros((height, width), np.uint8)
        _draw(text.encode(), face.rstrip('*').encode(), size, int(face.endswith('*')),
              0, width, height, a.ctypes.data)
    if not a.size:
        return None
    x, y, w, h = cv2.boundingRect(a)
    if w >= 2 and h >= 2:
        return cv2.copyMakeBorder(a[y:y+h, x:x+w], 1, 1, 2, 2, cv2.BORDER_CONSTANT)


def _clean(img):
    # Underlines interfere with descenders. Remove thin horizontal rules of either polarity.
    hor = np.ones((1, 15), np.uint8)
    ver = np.ones((3, 1), np.uint8)
    for _ in range(2):
        solid = cv2.morphologyEx(img, cv2.MORPH_CLOSE, hor)
        line = cv2.morphologyEx(solid, cv2.MORPH_BLACKHAT, ver)
        img = cv2.bitwise_not(cv2.add(img, line))
    return img


def _peaks(img, raster, count=1, threshold=0):
    """Both contrast polarities, suppressing duplicate peaks near each match."""
    r = cv2.matchTemplate(img, raster, cv2.TM_CCOEFF_NORMED)
    for i in range(count):
        lo, hi, p, q = cv2.minMaxLoc(r)
        value, (x, y) = (-lo, p) if -lo > hi else (hi, q)
        if i and value < threshold:
            break
        yield value, x, y
        if value < threshold:
            break
        if count > 1:
            r[max(y-4, 0):y+5, max(x-7, 0):x+8] = 0


def _near(img, raster, x, y, pad):
    h, w = raster.shape
    x1, y1 = max(0, x-pad), max(0, y-pad)
    win = img[y1:y+h+pad, x1:x+w+pad]
    if h <= win.shape[0] and w <= win.shape[1]:
        s, dx, dy = next(_peaks(win, raster))
        yield s, x1+dx, y1+dy


# Reuse the integral image across all templates instead of recalculating it
# during each normalized correlation. Keep OpenCV's raw correlation and do
# local variance, centering and peak selection in the short native loop.
_norm = _native.top_corr
_norm.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_int, ct.c_int,
                  ct.c_void_p, ct.c_int, ct.c_int, ct.c_void_p, ct.c_int, ct.c_float]
_norm.restype = ct.c_int


class FastSearch:
    def __init__(self, image):
        self.image = image
        integral, squared = cv2.integral2(image, sdepth=cv2.CV_32S, sqdepth=cv2.CV_64F)
        self.integral = integral
        # uint32 modular arithmetic stays exact for masks <= 65535 pixels.
        self.squared = squared.astype(np.uint64).astype(np.uint32)

    def peaks(self, raster, count=6, threshold=.75):
        if not raster.flags.c_contiguous:
            raster = np.ascontiguousarray(raster)
        dots = cv2.matchTemplate(self.image, raster, cv2.TM_CCORR)
        result = np.empty((count, 3), np.int32)
        n = _norm(self.integral.ctypes.data, self.squared.ctypes.data, self.integral.shape[1],
                  dots.ctypes.data, *dots.shape, raster.ctypes.data, *raster.shape,
                  result.ctypes.data, count, threshold)
        if n < 0:  # Uniform templates, exclusion overflows or unsupported sizes.
            yield from _peaks(self.image, raster, count, threshold)
            return
        scores = result.view(np.float32)[:, 0]
        for i in range(n):
            yield float(scores[i]), int(result[i, 1]), int(result[i, 2])


class Page:
    """Create once per screenshot. History is only a cache of likely font styles."""
    def __init__(self, path):
        self.raw = cv2.imread(str(path))
        if self.raw is None:
            raise ValueError(f'Cannot read screenshot {path}')
        img = cv2.cvtColor(self.raw, cv2.COLOR_BGR2GRAY)
        activity = cv2.absdiff(img, cv2.GaussianBlur(img, (3, 3), 0))
        active = (activity > 14).sum(0) > 3
        self.left = max(0, int(active.argmax()) - 24)
        right = min(img.shape[1], img.shape[1] - int(active[::-1].argmax()) + 24)
        self.img = _clean(img[:, self.left:right])
        self.half = cv2.pyrDown(self.img)
        self.history = Counter()
        self.coarse = FastSearch(self.half)
        self.fine = FastSearch(self.img)

    def _rank(self, pts):
        distinct = []
        for p in sorted(pts, reverse=True):
            _, x, y = p[:3]
            if not any(abs(x-u) < 12 and abs(y-v) < 7 for _, u, v, *_ in distinct):
                distinct.append(p)
            if len(distinct) >= 16:
                break
        out = []
        for ncc, x, y, face, size, query, w, h in distinct:
            left, top = int(x-w/2), int(y-h/2)
            off = left - self.left
            ink = self.img[top:top+h, off:off+w]
            rgb = self.raw[top:top+h, left:left+w]
            # A separate, colored label is slightly more likely to be a link
            # than a matching fragment inside a sentence or a longer number.
            color = min(float(np.mean(np.ptp(rgb, axis=2))) / 50, 1.)
            room = max(5, round(size * .55))
            bands = (self.img[top:top+h, max(0, off-room):off],
                     self.img[top:top+h, off+w:off+w+room])
            edge = max(10, ink.std())
            gaps = sum(max(0, 1-b.std()/edge) if b.size else 1. for b in bands)
            score = ncc + .034*gaps + .045*color - .05
            out.append((round(float(score), 5), x, y, face, size, query, round(ncc, 5),
                        round(float(gaps), 3), round(color, 3)))
        return sorted(out, reverse=True)[:8]

    def find(self, t):
        """Return up to eight (score,x,y,font,px,query,NCC,isolation,color) tuples.

        Coordinates are in original pixels. The score ranks candidates by similarity.
        Its maximum is 1.063. Compare both score and runner-up margin.
        """
        t = ' '.join(t.split())
        if not t:
            return []
        cjk = bool(re.search('[\u3000-\u9fff]', t))
        faces = _CJK if cjk else _LATIN
        # Long links often contain a count, badge, time or several lines.
        text = t.split()[0][:8] if cjk and len(t) > 6 else t[:18].strip()
        if len(text) == 1 and len(t) > 1:
            text = t[:8].strip()
        pts, seen, style = [], set(), {}
        best = 0.

        def evaluate(task):
            face, size, query, exact = task
            raster = _render(query, face, size)
            if raster is None:
                return ()
            h, w = raster.shape
            if w >= self.img.shape[1] or h >= self.img.shape[0]:
                return ()
            if exact:
                matches = self.fine.peaks(raster, 6, .68)
            else:
                small = cv2.pyrDown(raster)
                matches = (p for _, x, y in self.coarse.peaks(small)
                           for p in _near(self.img, raster, x*2, y*2, 2))
            return [(s, self.left+x+w/2, y+h/2, face, size, query, w, h)
                    for s, x, y in matches]

        def batch(keys, exact=False):
            nonlocal best
            tasks = []
            for key in keys:
                if (*key, exact) in seen or (*key, True) in seen:
                    continue
                seen.add((*key, exact))
                tasks.append((*key, exact))
            if not tasks:
                return
            results = map(evaluate, tasks) if len(tasks) == 1 else _pool.map(evaluate, tasks)
            for task, group in zip(tasks, results):
                key = task[:3]
                for pt in group:
                    style[key] = max(style.get(key, 0), pt[0])
                    best = max(best, pt[0])
                    pts.append(pt)

        def sweep(styles, sizes, stop, query=text):
            for size in sizes:
                if best >= stop:
                    break
                batch((face, size, query) for face in styles)

        def refine(k):
            # Search page-wide at full resolution to recover near-duplicates
            # that downsampling made indistinguishable, especially digits.
            batch(sorted(style, key=style.get, reverse=True)[:k], exact=True)

        batch((face, size, text) for (face, size), _ in self.history.most_common(5)
              if face in faces or (not cjk and face in _FILES))
        sweep(faces[:5], _COMMON, .925)
        if best < .865 or len(text) <= 3:
            sweep(faces, _SIZES, .915)
        if best < .80 or (cjk and len(text) <= 2 and len(t) > len(text)):
            sweep(faces[:6 if cjk else 4], _LARGE, .955)
            if not cjk:
                sweep(('HelveticaNeue-Italic', 'Arial'), (12, 13, 14, 16, 15, 17, 18), .955)
        refine(1 if best >= .925 else (5 if best < .80 else 3))
        out = self._rank(pts)
        gap = out[0][0] - out[1][0] if len(out) > 1 else 1
        ambiguous = gap < .065 or any(c.isdigit() for c in text)
        if not cjk and out and (best < .785 or (best < .92 and ambiguous)):
            # FreeType uses different kerning and hinting. Also consider
            # capitalized headings or a visible prefix in a clipped link.
            queries = [text]
            if best < .68 and len(text) >= 13:
                queries.append(text[:9].rstrip())
            if best < .69 and text != text.upper():
                queries.append(text.upper())
            for query in queries:
                sweep(_FILES, (14, 16, 13, 15, 12, 17, 18, 11, 10, 9, 19), .965, query)
                if best > .87:
                    break
            if best < .75:
                sweep(_FILES, range(20, 33), .965)
            refine(3)
            out = self._rank(pts)
        if out and out[0][0] > .80:
            self.history[out[0][3:5]] += 1
        return out
