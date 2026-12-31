"""count.py: how many messages came out right for each wording. Half 0 was used for choosing the words, half 1 was not."""
import collections, json
from pathlib import Path
c = collections.defaultdict(lambda: [0, 0])
for r in map(json.loads, open(Path(__file__).resolve().parent / "answers.jsonl")):
    for k in (r["id"].split("-")[0], "all"): c[r["half"], r["wording"], k][0] += r["ok"]; c[r["half"], r["wording"], k][1] += 1
for half, w in dict.fromkeys(k[:2] for k in sorted(c, key=lambda k: k[0])): print(f"half {half}  {w:16}" + "  ".join(f"{k} {c[half, w, k][0]:2}/{c[half, w, k][1]}" for k in ("ariel", "other", "mixed", "all")))
