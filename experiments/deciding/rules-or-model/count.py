"""count.py: the table of rules-or-model, out of the raw answers in bench/results"""
import json, statistics as st
from pathlib import Path
R = Path(__file__).resolve().parents[3] / "bench/results"; SETS = ("set1", "set4", "set7")
load = lambda way: {(s, x["id"]): x for s in SETS for x in map(json.loads, open(R / (way % s)))}  # noqa: E731
WAYS = {"early version": "history/oldmode-%s.jsonl", "the model decides (version 27)": "history/27-%s.jsonl", "MiniSkydive, unchanged": "comparison/upstream-%s.jsonl"}
for name, way in WAYS.items():
    a = load(way); s = [r["s"] for x in a.values() for r in x["R"]]
    print(f"{name:32} right {sum(x['ok'] for x in a.values())}/{len(a)}   asked first in {'(not recorded)' if 'upstream' in way else sum(any(r['held'] for r in x['R']) for x in a.values())} tasks   seconds a sentence: median {st.median(s):.1f}, mean {st.mean(s):.1f}")
first, again = load(WAYS["early version"]), load("history/oldmode-yes-%s.jsonl")
print(f"early version, its {len(again)} wrong tasks once more with a yes after every question: {sum(x['ok'] for x in again.values())} right; together at most {sum(x['ok'] or again.get(k, {}).get('ok', False) for k, x in first.items())}/{len(first)}")
