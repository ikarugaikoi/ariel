"""compare.py [answers.csv]: right answers and time, set by set"""
import csv, os, statistics as st, sys
R = list(csv.DictReader(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "answers.csv"))))
def show(name, K):
    q, v = ([int(r[m + "_right"]) for r in K] for m in ("qwen4", "venus")); s = [st.median(float(r[m + "_seconds"]) for r in K) for m in ("qwen4", "venus")]
    print(f"{name:5} {len(K):4}  Qwen4 {sum(q):3}  Venus {sum(v):3}  only Qwen4 {sum(a > b for a, b in zip(q, v)):2}  only Venus {sum(a < b for a, b in zip(q, v)):2}  median s {s[0]:.1f} / {s[1]:.1f}")
for s in dict.fromkeys(r["set"] for r in R): show(s, [r for r in R if r["set"] == s])
show("all", R); K = [r for r in R if r["venus_low_thinking_right"] and r["set"] == "set4"]
for n, c in (("its form", "venus_low_thinking"), ("our form", "venus_our_form_low_thinking")): print("set4 with low thinking,", n + ": Venus", sum(int(r[c + "_right"]) for r in K), "of", len(K), "median s", round(st.median(float(r[c + "_seconds"]) for r in K), 1))
