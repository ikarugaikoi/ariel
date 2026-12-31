"""score.py ears <cases.json> <out.jsonl>  |  score.py eyes <targets.json> <out.jsonl>     The same script marked the practice and the hidden exam."""
import json, re, statistics as st, sys
from collections import defaultdict
kind, cases, R = sys.argv[1], json.load(open(sys.argv[2])), [json.loads(l) for l in open(sys.argv[3])]; show = "-v" in sys.argv; tab = defaultdict(lambda: [0, 0]); bad = []
norm = lambda s: re.sub(r"[\W_]+", "", s).lower().replace("一下", "").replace("吧", "")
def close(a, b):
    """edits between what was said and what was noted, as a share of what was said"""
    a, b = norm(a), norm(b); d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, y in enumerate(b, 1): p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (x != y))
    return d[-1] / max(1, len(a))
if kind == "ears":
    by = {r["file"]: r for r in R}; w = []; act = quiet = 0
    for c in cases:
        r = by.get(c["file"]); q = [x["text"] for x in r["requests"]] if r else []
        if c["act"]: ok = len(q) == 1 and all(any(norm(v) in norm(q[0]) for v in ([k] + (["finder"] if k == "访达" else []))) for k in c["key"][:1]) and (c["kind"] == "app" or close(c["said"], q[0]) <= .2)
        else: ok = not q
        n = c["kind"] if c["act"] else "leave alone"; tab[n][0] += ok; tab[n][1] += 1; w += [x["after_s"] for x in (r or {}).get("requests", [])[:1] if ok and c["act"]]
        if not ok: bad.append((c["file"], c["said"], q))
    print("ears", f"{sum(a for a, _ in tab.values())}/{sum(b for _, b in tab.values())}", {k: f"{a}/{b}" for k, (a, b) in tab.items()}, "seconds from the last word to the note:", round(st.median(w), 2) if w else None)
else:
    by = {r["page"] + r["t"]: r for r in R}; near = 0
    for t in cases:
        r = by.get(t["page"] + t["t"]); L, T, Ri, B = t["b"]; ok = bool(r) and r.get("x") is not None and L - 2 <= r["x"] <= Ri + 2 and T - 2 <= r["y"] <= B + 2; tab[t["page"]][0] += ok; tab[t["page"]][1] += 1
        if not ok: d = [round(r["x"] - (L + Ri) / 2), round(r["y"] - (T + B) / 2)] if r and r.get("x") is not None else None; bad.append((t["page"], t["t"], d)); near += bool(d) and abs(d[0]) < 70 and abs(d[1]) < 30
    print("eyes", f"{sum(a for a, _ in tab.values())}/{sum(b for _, b in tab.values())}", "near misses", near, {k: f"{a}/{b}" for k, (a, b) in tab.items()})
if show: [print("  ", *x) for x in bad]
