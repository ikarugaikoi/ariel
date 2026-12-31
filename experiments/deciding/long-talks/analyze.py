"""analyze.py [-v]: four ways on the same talks: earlier thoughts gone/kept x memory 24/all, out of scores.csv.
The unit is the talk; intervals resample talks, p flips signs. The first part is what plan.md announced, the second was added after the results were seen."""
import collections, csv, random, sys
from pathlib import Path
H = Path(__file__).resolve().parent; ARMS = ("gone24", "kept24", "goneall", "keptall"); D = collections.defaultdict(lambda: collections.defaultdict(list))
for r in csv.DictReader(open(H / "scores.csv")):
    r = {k: v if k in ("kind", "thread", "way", "answer") else float(v) for k, v in r.items()}; r["ok"] = r["answer"] == "right"; D[r["seed"]][r["way"]].append(r)
T = [D[k] for k in sorted(D)]
print(len(T), "talks,", sum(len(v["gone24"]) for v in T), "sentences in each way")
CON = {"thoughts kept - gone": dict(gone24=-.5, goneall=-.5, kept24=.5, keptall=.5), "memory all - 24": dict(gone24=-.5, kept24=-.5, goneall=.5, keptall=.5), "interaction": dict(gone24=1, kept24=-1, goneall=-1, keptall=1),
       "keptall - gone24 (then)": dict(gone24=-1, keptall=1), "goneall - gone24 (then)": dict(gone24=-1, goneall=1), "keptall - goneall": dict(goneall=-1, keptall=1), "kept24 - gone24": dict(gone24=-1, kept24=1)}


def test(name, part, val=lambda r: float(r["ok"]), f=lambda v: f"{v:.1%}", con=("thoughts kept - gone", "memory all - 24")):
    rows = [({a: sum(val(r) for r in v[a] if part(r)) for a in ARMS}, sum(part(r) for r in v["gone24"])) for v in T]; rows = [x for x in rows if x[1]]; n = sum(x[1] for x in rows)
    if not n: return
    print(f"{name}  (n={n} per way)   " + "  ".join(f"{a} {f(sum(x[0][a] for x in rows) / n)}" for a in ARMS)); R = random.Random(1)
    for c in con:
        d = [(sum(w * x[0][a] for a, w in CON[c].items()), x[1]) for x in rows]; m = sum(x[0] for x in d) / n; B = sorted(sum(x[0] for x in s) / sum(x[1] for x in s) for s in (R.choices(d, k=len(d)) for _ in range(4000)))
        P = (1 + sum(abs(sum(x[0] * R.choice((-1, 1)) for x in d)) >= abs(m * n) - 1e-9 for _ in range(4000))) / 4001; print(f"      {c:26} {f(m):>8}  (95% {f(B[100])} .. {f(B[3899])})  p={P:.4f}")


dep = lambda r: r["kind"] != "plain"; num = lambda v: f"{v:.2f}"  # noqa: E731
print("\n--- announced in plan.md")
test("MAIN needs something from before", dep, con=list(CON)[:6])
for k in ("plain", "old", "seen", "done", "rule", "own"): test(k, lambda r, k=k: r["kind"] == k)
for lo, hi in ((0, 24), (24, 36), (36, 49)): test(f"needs something, sentence {lo + 1}-{hi}", lambda r: dep(r) and lo <= r["place"] < hi)
for lo, hi in ((0, 12), (12, 24), (24, 36), (36, 49)): test(f"first answer has a thought, sentence {lo + 1}-{hi}", lambda r: lo <= r["place"] < hi, lambda r: r["first_thought"])
test("all sentences", lambda r: True); test("seconds per sentence", lambda r: True, lambda r: r["seconds"], num); test("tokens written per sentence", lambda r: True, lambda r: r["tokens_out"], num); test("looks per sentence", lambda r: True, lambda r: r["looks"], num)
test("prompt at the last five sentences", lambda r: r["place"] >= 44, lambda r: r["prompt"], num)
print("\n--- added after the results were seen")
wrong = lambda r: float(r["answer"] == "claims"); more = ("thoughts kept - gone", "keptall - goneall", "kept24 - gone24")  # noqa: E731
test("wrong and said as if right, all sentences", lambda r: True, wrong, con=more)
sums = lambda r: r["thread"] == "sheet" and r["kind"] == "plain" and r["question"]  # "how much are rent and food together?"  # noqa: E731
test("sum of two cells: right", sums, con=more); test("sum of two cells: wrong and said as if right", sums, wrong, con=more)
test("sum of two cells: the same without one look at the table", sums, lambda r: float(r["answer"] == "claims" and r["steps"] <= 1), con=more)
test("needs something, without the table", lambda r: dep(r) and r["thread"] != "sheet")
print("sentences in which it thought until the limit (2500 tokens):", {a: int(sum(r["full"] for v in T for r in v[a])) for a in ARMS})
later = collections.defaultdict(list)
for r in csv.DictReader(open(H / "scores-later.csv")): later[r["way"]].append(r)
for w, v in later.items(): d = [r for r in v if r["kind"] != "plain"]; print(f"afterwards, remember all, {w}: needs something {sum(r['answer'] == 'right' for r in d)}/{len(d)}, all {sum(r['answer'] == 'right' for r in v)}/{len(v)}, {sum(float(r['seconds']) for r in v) / len(v):.1f} s a sentence")
if "-v" in sys.argv:
    c = collections.defaultdict(lambda: [0] * 5)
    for v in T:
        for i, a in enumerate(ARMS):
            for r in v[a]: c[r["thread"], r["kind"]][i] += r["ok"]; c[r["thread"], r["kind"]][4] += not i
    for k, x in sorted(c.items()): print(k, x[4], "  ".join(f"{a} {x[i] / x[4]:.0%}" for i, a in enumerate(ARMS)))
