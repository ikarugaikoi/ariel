"""blank-cells.py <pattern…>: how many 32x32 cells of these screenshots are of one colour? Prints numbers only."""
import glob, io, random, statistics as st, sys
import numpy as np; from PIL import Image
files = [f for p in sys.argv[1:] for f in glob.glob(p, recursive=True)]; random.seed(1); random.shuffle(files); flat, one = [], []
for f in files[:150]:
    a = np.asarray(Image.open(f).convert("RGB").resize((1920, 1088)), dtype=np.int16).reshape(34, 32, 60, 32, 3)
    d = (a.max(axis=(1, 3)) - a.min(axis=(1, 3))).max(axis=-1) <= 8; m = np.median(a, axis=(1, 3)) // 6; flat.append(d.mean())
    v = [tuple(c) for c in m[d]]; one.append(max((v.count(c) for c in set(v)), default=0) / 2040)
q = lambda x: [round(float(np.quantile(x, p)), 2) for p in (.1, .25, .5, .75, .9)]
print(len(flat), "pictures; share of plain cells (10, 25, 50, 75, 90 %)", q(flat), "; share of the most frequent colour", q(one))
