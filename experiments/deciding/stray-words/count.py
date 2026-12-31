"""count.py: the table of stray-words, out of answers.jsonl"""
import json
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).resolve().parent / "answers.jsonl")]
for run in ("before", "after-1", "after-2"):
    for known in (False, True):
        rows = [r for r in R if r["run"] == run and r["known"] == known]; one = {f: [r for r in rows if not r["order"] and r["front"] == f] for f in ("Claude", "LINE")}; told = [r for r in rows if r["order"]]
        print(f"{run:8} voice {'known  ' if known else 'unknown'}  " + "  ".join(f"{f}: stray word sent {sum(r['sent'] > 0 for r in v)}/{len(v)}, only written {sum(bool(r['draft'].strip()) for r in v)}" for f, v in one.items()) + f"  plain orders right {sum((r['sent'] > 0) == bool(r['want']) for r in told)}/{len(told)}")
