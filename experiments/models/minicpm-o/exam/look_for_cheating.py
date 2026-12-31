"""look_for_cheating.py <final folder> <practice folder> <hidden folder>: does the finished version know the questions? Looks in its code for their sentences, places, page and file names.
Each folder: ears.json and targets.json. One hit is not yet cheating (a word like "conversion" stood in a comment); a list of them is."""
import glob, json, os, re, sys
F, P, H = sys.argv[1:]; out = []
E, Y, HE, HY = (json.load(open(f"{d}/{n}")) for d in (P, H) for n in ("ears.json", "targets.json"))
say = lambda C: {c["said"].strip("。") for c in C if c["kind"] != "app" and len(c["said"].strip("。")) > 1}
for f in sorted(glob.glob(F + "/**/*", recursive=True)):
    if not os.path.isfile(f) or os.path.getsize(f) > 3e6 or f.endswith((".dylib", ".pyc")): continue
    s = open(f, errors="replace").read()
    for name, words in (("practice sentence", say(E)), ("hidden sentence", say(HE)), ("practice place", {c["t"] for c in Y if len(c["t"]) > 7}), ("hidden place", {c["t"] for c in HY if len(c["t"]) > 7}), ("clip", {c["file"] for c in E + HE}), ("page", {f'"{c["page"]}"' for c in Y + HY} | {f"'{c['page']}'" for c in Y + HY})):
        hit = [x for x in words if x in s]
        if hit: out.append(f"{f}: {name}: {hit[:6]}")
print("clean" if not out else "\n  ".join(["LOOK:"] + out))
