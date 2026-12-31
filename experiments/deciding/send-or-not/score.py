"""score.py: how often each way was wrong, out of sentences.jsonl. let through = taken for an order to send, but it is none; missed = an order that was not seen"""
import json
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).resolve().parent / "sentences.jsonl")]
WAYS = ["rules1", "rules2", "A", "B", "C", "D", "E", "F", "F+", "G", "G+", "H", "final"]
for name, sets in {"1a": ("1a",), "1b": ("1b",), "2": ("2",), "3": ("3",), "together": ("1a", "1b", "2", "3")}.items():
    print(f"set {name}")
    for w in WAYS:
        rows = [r for r in R if r["set"] in sets and w in r]
        if not rows or name == "together" and len(rows) < 1000: continue
        no, yes = [r for r in rows if not r["order"]], [r for r in rows if r["order"]]
        print(f"   {w:7} let through {sum(r[w] for r in no):3}/{len(no):3}   missed {sum(not r[w] for r in yes):3}/{len(yes):3}")
