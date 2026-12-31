"""scores.py: every table of README.md, worked out again from the files in the folders beside it and from bench/results. Python 3 alone is enough."""
import csv, json, statistics as st
from collections import defaultdict
from pathlib import Path
H = Path(__file__).resolve().parent; RESULTS = H.parents[1] / "bench/results"
rows = lambda f: list(csv.DictReader(open(H / f)))
med = lambda v: st.median(map(float, v))
def head(s): print(f"\n== {s}")


head("first-round")
K = ("caption", "lag", "text", "act", "total")
runs = defaultdict(list)
for r in rows("first-round/other-runs.csv"): runs[r["desk"], r["version"]].append({**r, "ok": int(r["right"])})
for name in ("before", "after"): runs["moving, three rounds", name] = json.load(open(RESULTS / f"latency/{name}.json"))
for (desk, name), X in runs.items():
    cases = list(dict.fromkeys(x["case"] for x in X)); out = []
    for k in K:
        m = [med(v) for c in cases if (v := [x[k] for x in X if x["case"] == c and x[k] not in ("", None)])]; out.append(f"{k} {st.mean(m):.2f}" if m else f"{k} -")
    print(f"{desk:21} {name[:70]:70} right {sum(x['ok'] for x in X)}/{len(X)}  ", *out)

head("picture-size: whole tasks, bench/results/history")
def history(v):
    d = {}
    for s in range(1, 8):
        f = RESULTS / f"history/{v}-set{s}.jsonl"
        if f.exists(): d |= {(s, r["id"]): r for r in map(json.loads, open(f))}
    return d
for a, b, what in (("27", "28", "1920 | 1280 (and other small changes)"), ("28full", "28", "1920 | 1280, same version"), ("27", "27e1280", "1920 | 1280"), ("27", "27e1600", "1920 | 1600")):
    A, B = history(a), history(b); k = set(A) & set(B); s = lambda D: st.median(x["s"] for i in k for x in D[i]["R"])
    print(f"{what:40} {len(k)} tasks  right {sum(A[i]['ok'] for i in k)} | {sum(B[i]['ok'] for i in k)}   median of a sentence {s(A):.1f} | {s(B):.1f} s")
C = defaultdict(list)
for r in rows("picture-size/clicks-first-prompt.csv"): C["the long first prompt, " + r["picture width"]].append((r["hit"], None))
for r in rows("picture-size/second-look.csv"): C[r["way"]].append((r["hit"], float(r["seconds"]) or None))
for n, v in C.items(): t = [x for _, x in v if x]; print(f"{n:48} hit {sum(int(h) for h, _ in v)}/{len(v)}", f"  {st.median(t):.2f} s" if t else "")

head("open-conversation: milliseconds after the page turned green")
C = defaultdict(list)
for r in rows("open-conversation/rounds.csv"): C[r["version"]].append(r)
for n, X in C.items(): print(f"{n:20} {len(X)} rounds  " + "  ".join(f"{k} {med(x[k] for x in X):.0f}" for k in ("asked ms", "first word ms", "clicked ms", "tokens read anew")), f"  clicked {min(int(x['clicked ms']) for x in X)}-{max(int(x['clicked ms']) for x in X)}")

head("think-ahead: python3 think-ahead/compare.py ['four at once' | alone]")

head("changed-cells")
C = defaultdict(dict)
for r in rows("changed-cells/clicks.csv"): C[r["holes"], r["way"]][r["target"]] = int(r["hit"])
for (h, w), v in C.items(): base = C[h, "whole picture"]; print(f"clicks, holes {h}: {w:56} {sum(v.values())}/{len(v)}   the whole picture on the same {sum(base[i] for i in v)}")
C = defaultdict(list)
for r in rows("changed-cells/tasks.csv"): C[r["way"], "set6, three times" if r["set"] == "set6" else "the other six sets, once"].append(r)
for (w, s), X in C.items(): print(f"tasks, {s:26} {w:14} right {sum(int(x['right']) for x in X)}/{len(X)}  steps {sum(int(x['steps']) for x in X)}  mean {st.mean(float(x['seconds']) for x in X):.1f} s")
C = defaultdict(list)
for r in rows("changed-cells/picture-times.csv"): C[r["test"], r["encoded"]].append(r["ms to read"])
for (t, e), v in C.items(): print(f"reading one new picture, {t}: {e} {med(v):.0f} ms ({len(v)})")

head("smaller-pieces: the same answer as when it was recorded")
C = defaultdict(list)
for r in rows("smaller-pieces/replays.csv"): C[r["way"]].append(r)
control = {r["step"]: r["answer"] for r in C["whole, again (control)"]}
for n, X in C.items(): print(f"{n:50} same {sum(x['answer'] == 'same' for x in X)}/{len(X)}  control {sum(control[x['step']] == 'same' for x in X)}  other place {sum(x['answer'] == 'other place' for x in X)}  mean {st.mean(float(x['seconds']) for x in X):.2f} s  first word {st.mean(float(x['seconds to the first word']) for x in X):.2f} s")

head("memory-caps")
C = defaultdict(list)
for r in rows("memory-caps/splash-32gb.csv"): C[r["part"], r["limit"]].append(r)
for (p, l), X in sorted(C.items()): print(f"{p:24} {l:24} {len(X):2} requests  first word {med(x['seconds to the first word'] for x in X):.2f} s  counted right {sum(int(x['right (see README)']) for x in X)}")
C = defaultdict(list)
for r in rows("memory-caps/tasks.csv"): C[r["limit"]].append(r)
for l, X in C.items(): print(f"tasks, {l}: right {sum(int(x['right']) for x in X)}/{len(X)}")

head("second-speed-up")
C = defaultdict(list)
for r in rows("second-speed-up/jobs.csv"): C[r["jobs"], r["version"]].append(r); C["all", r["version"]].append(r)
for (j, v), X in C.items():
    good = [x for x in X if x["right"] == "1"]; print(f"{j:18} {v:7} right {len(good)}/{len(X)}  finished after {med(x['seconds to the finished job'] for x in good):.1f} s  free after {med(x['seconds until Ariel is free'] for x in X):.1f} s  clicks {sum(int(x['clicks']) for x in X)}, needed {sum(int(x['clicks needed']) for x in X)}")
for v in ("before", "after"): t = [int(r[k]) for r in rows("second-speed-up/reaction-game.csv") if r["version"] == v for k in "12345"]; print(f"reaction game {v}: {len(t)} rounds, median {st.median(t):.0f} ms, slowest {max(t)}")

head("step-times")
S = [r for r in rows("step-times/requests.csv") if r["kind"] == "step"]; N = [r for r in S if 1500 <= int(r["tokens read anew"]) < 3000]
for n, X in (("all steps", S), ("steps with one new picture", N)):
    e = [float(r["end s"]) for r in X]; f = [float(r["first word s"] or r["end s"]) for r in X]; t = [float(r["thought until s"] or a) - a for r, a in zip(X, f)]
    print(f"{n:28} {len(X)}  reading {st.mean(f):.2f}  thinking {st.mean(t):.2f}  writing {st.mean(c - a - b for a, b, c in zip(f, t, e)):.2f}  together {st.mean(e):.2f} s")
S = rows("step-times/steps.csv"); L = [r for r in S if r["step"] != "1"]
for n, X in (("first steps", [r for r in S if r["step"] == "1"]), ("later steps", L)): print(f"{n:28} {len(X)}  " + "  ".join(f"{k} {st.mean(float(r[k]) for r in X):.2f} (median {med(r[k] for r in X):.2f})" for k in ("model s", "doing s", "waiting for the screen s")))
