"""score.py [runs folder]: right answers and time per sentence for each run, and the tasks two sides disagree on (-v)."""
import collections, glob, json, statistics as st, sys
from pathlib import Path
where = Path(next((a for a in sys.argv[1:] if not a.startswith("-")), Path(__file__).parent / "runs"))
load = lambda d: [json.loads(l) for f in sorted(glob.glob(f"{d}/r*.jsonl")) for l in open(f)]  # noqa: E731
runs = {d.name: load(d) for d in sorted(where.iterdir()) if d.is_dir()}
total = collections.defaultdict(list)
for name, rows in runs.items():
    side, _, sett = name.rpartition("-"); total[side] += rows
    s = [x["s"] for r in rows for x in r["R"]]
    if s: print(f"{name:18} {sum(r['ok'] for r in rows):3}/{len(rows):3}   median {st.median(s):4.1f} s   mean {st.mean(s):4.1f} s")
for side, rows in total.items():
    s = [x["s"] for r in rows for x in r["R"]]
    if s: print(f"{side.upper():18} {sum(r['ok'] for r in rows):3}/{len(rows):3} = {sum(r['ok'] for r in rows) / len(rows):.0%}   median {st.median(s):.1f} s   mean {st.mean(s):.1f} s   slowest tenth from {sorted(s)[int(len(s) * .9)]:.1f} s")
if "-v" in sys.argv and len(total) == 2:
    a, b = total; A, B = ({(n, r["id"]): r for n in runs if n.startswith(x + "-") for r in runs[n]} for x in (a, b)); key = lambda k: (k[0].rpartition("-")[2], k[1])  # noqa: E731
    B = {key(k): r for k, r in B.items()}
    for k, r in A.items():
        o = B.get(key(k))
        if o and o["ok"] != r["ok"]: print(f"  {key(k)[0]} {k[1]:5} right: {a if r['ok'] else b:9} {'/'.join(x['said'] for x in r['R'])[:70]}")
