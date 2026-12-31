"""count.py: the tables of caret-and-send-word, out of results.csv"""
import collections, csv, statistics as st
from pathlib import Path
c = collections.OrderedDict(); GROUP = {"m": "move the caret", "i": "put words in", "k": "add, change, delete", "w": "only write", "s": "told to send"}; X = {"z": "stray remarks", "y": "plain orders", "v": "go on playing", "w": "two of set4"}
for r in csv.DictReader(open(Path(__file__).resolve().parent / "results.csv")):
    t = r["task"]; g = {"caret": GROUP, "send": GROUP, "others": X}.get(r["part"], {}).get(t[0], r["set"]) if not r["version"].startswith("told") else "play and pause, v01 to v07"
    a = c.setdefault((r["part"], r["version"]), collections.OrderedDict()); a.setdefault(g, []).append(r); a.setdefault("all", []).append(r)
for (part, version), a in c.items():
    print(f"{part:9} {version:32}" + "  ".join(f"{g} {sum(int(r['right']) for r in v)}/{len(v)}" for g, v in sorted(a.items(), key=lambda x: x[0] == "all")) + f"  median {st.median(float(r['seconds']) for r in a['all']):.1f} s")
