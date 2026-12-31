"""Optional macOS Vision helper, to be invoked inside the GPU queue only.

Only the image path is sent to the OCR executable. The query is matched locally.
The framework keeps compiled kernels in the workspace. Recognized text is
cached only within this process and invalidates when the input file changes.
"""
from collections import OrderedDict
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
import unicodedata as ud

_HERE = Path(__file__).resolve().parent
_EXEC = _HERE/'screenread'
_HOME = _HERE.parent / 'home' / 'ocr'


class Reader:
    """At most one CLI invocation per page version, optional grouped prefill."""
    def __init__(self, executable=_EXEC, home=_HOME, spans=False):
        self.executable = Path(executable)
        self.home = Path(home)
        self.spans = spans
        self.pages = OrderedDict()
        self.started = False
        self.unavailable = False
        self.seconds = 0.

    def _scan(self, keys):
        if self.unavailable or self.seconds > 180 or not keys:
            return
        start = monotonic()
        try:
            tmp, cache = self.home/'tmp', self.home/'Library'/'Caches'
            tmp.mkdir(exist_ok=True, parents=True)
            cache.mkdir(exist_ok=True, parents=True)
            # Scope the writable framework caches exclusively to the child.
            env = dict(os.environ, HOME=str(self.home), CFFIXED_USER_HOME=str(self.home),
                       TMPDIR=str(tmp), XDG_CACHE_HOME=str(cache),
                       OCR_SPANS='1' if self.spans else '0')
            files = [key[0] for key in keys]
            timeout = (75 if not self.started else 3) + len(files)*1.5
            self.started = True
            out = subprocess.run([self.executable, *files], env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 check=True, timeout=timeout)
            records = [json.loads(x) for x in out.stdout.splitlines()]
            if len(records) != len(files):
                raise ValueError('incomplete response')
            for key, r in zip(keys, records):
                if r['image'] != key[0].name:
                    raise ValueError('out-of-order response')
                self.pages[key] = Index(r)
                if len(self.pages)>32:
                    self.pages.popitem(last=False)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            # A missing binary, unavailable framework or timeout costs one attempt.
            self.unavailable = True
            print(f'Optional OCR unavailable ({type(exc).__name__}). Using other inputs.',file=sys.stderr)
        finally:
            self.seconds += monotonic()-start

    @staticmethod
    def _key(path):
        path = Path(path).resolve()
        s = path.stat()
        return path, s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns

    def prepare(self, paths):
        """Optional. Pre-read a short batch without any queries or labels."""
        keys = list(dict.fromkeys(self._key(path) for path in paths))
        missing = [k for k in keys[:32] if k not in self.pages]
        for i in range(0,len(missing),8):
            self._scan(missing[i:i+8])

    def get(self,path):
        key = self._key(path)
        if key in self.pages:
            self.pages.move_to_end(key)
        else:
            self._scan([key])
        return self.pages.get(key)


def _is_wide(c):
    return ud.east_asian_width(c) in ('W','F')


def _width(c):
    if _is_wide(c): return 1.
    if c in " ilIft'!.,:;/|": return .27
    if c in "mMW@%&": return .85
    return .68 if c.isupper() else .53


def _text(s):
    return ud.normalize('NFKC',s).casefold()


def _packed(s):
    chars, pos = [], []
    for i,c in enumerate(s):
        for d in _text(c):
            if d.isalnum():
                chars.append(d)
                pos.append(i)
    return ''.join(chars),pos


def _separate(c,d):
    return not (c.isalnum() and d.isalnum() and _is_wide(c)==_is_wide(d) and c.isdigit()==d.isdigit())


@dataclass(frozen=True)
class Match:
    x: float
    y: float
    score: float
    unique: bool
    full: bool


class _Line:
    def __init__(self, data):
        self.text, self.box, self.confidence, self.boxes = data
        self.key, self.index = _packed(self.text)
        self.width = [0.]
        for c in self.text:
            self.width.append(self.width[-1]+_width(c))

    def _center(self, l, r):
        a,b,c,d = self.box
        if l==0 and r==len(self.text):
            return (a+c)/2,(b+d)/2
        boxes, width = self.boxes, self.width
        if len(boxes)==len(self.text) and boxes[l] and boxes[r-1]:
            i,j=l,r
            while i>0 and boxes[i-1]==boxes[i]:
                i-=1
            while j<len(boxes) and boxes[j]==boxes[j-1]:
                j+=1
            first,last=boxes[l],boxes[r-1]
            x1,x2=first[0],last[2]
            if x2>x1:
                scale=(x2-x1)/(width[j]-width[i])
                x1+=(width[l]-width[i])*scale
                x2-=(width[j]-width[r])*scale
                return (x1+x2)/2,(first[1]+last[3])/2
        # A detector line can span several adjacent links.
        return a+(c-a)*(width[l]+width[r])/(2*width[-1]),(b+d)/2

    def find(self, label, compact, query):
        i = self.key.find(query)
        while i >= 0:
            j=i+len(query)
            l,r=self.index[i],self.index[j-1]+1
            s=self.text
            full=i==0 and j==len(self.key)
            left=l==0 or _separate(s[l-1],s[l])
            right=r==len(s) or _separate(s[r-1],s[r])
            score=1-.04*(1-self.confidence)
            if compact not in ''.join(_text(s[max(l-3,0):r+3]).split()):
                score-=.07
            if not full: score-=.03
            if not left: score-=.15
            if not right: score-=.15
            if label not in s: score-=.015
            if len(query)<3 and not full: score-=.025
            yield score, *self._center(l,r),full
            i=self.key.find(query,i+1)


class Index:
    def __init__(self, record):
        self.lines = [_Line(line) for line in record['lines'] if line[0]]
        self.w,self.h=record['w'],record['h']

    def find(self,text):
        query,_=_packed(text)
        if not query: return None
        compact=''.join(_text(text).split())
        picks=[p for line in self.lines for p in line.find(text,compact,query)]
        if not picks: return None
        score,x,y,full=max(picks,key=lambda p:p[0])
        if not (0<=x<self.w and 0<=y<self.h): return None
        distinct=any(s>=score-.09 and (abs(x-u)>24 or abs(y-v)>10)
                     for s,u,v,_ in picks)
        return Match(x,y,score,not distinct,full)


def decisive(text, match):
    """A unique, sufficiently long text match can skip a more expensive search."""
    if not match or not match.unique or match.score<.92:
        return False
    q,_=_packed(text)
    width=sum(2 if _is_wide(c) else 1 for c in q)
    return not q.isdecimal() and (width>=5 or match.full and width>=4)


def resolve(text, pts, match, hint=None):
    """Fallback for uncertain visual matches. Return None to defer to the model."""
    if decisive(text,match):
        return match.x,match.y,'ocr'
    if not match or not match.unique or match.score<.81:
        return None
    if pts:
        for s,x,y,*_ in pts:
            if s>=max(.58,pts[0][0]-.13) and abs(x-match.x)<=35 and abs(y-match.y)<=10:
                return x,y,'ocr+glyph'
    if hint and all(c is not None for c in hint):
        if math.hypot((match.x-hint[0])/65,(match.y-hint[1])/22) < 1:
            return match.x,match.y,'ocr+model'
    return None


reader = Reader(spans=True)
