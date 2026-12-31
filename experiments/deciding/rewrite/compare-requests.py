"""compare-requests.py <old> <new>: the requests of two versions, out of <old>-0.json … <new>-2.json as record-requests.py writes them: the same, byte for byte?"""
import difflib, json, re, sys
a, b = ({k: v for n in '012' for k, v in json.load(open(f'{p}-{n}.json')).items()} for p in sys.argv[1:3]); same = 0; total = 0
clean = lambda t: re.sub(r"\d+\.\d 秒", "N 秒", t)  # noqa: E731
for k in a:
    x, y = ([clean(json.dumps(r, ensure_ascii=False)) for r in v[k]["sent"] if "语音助手替用户写消息" not in json.dumps(r, ensure_ascii=False)[:400]] for v in (a, b)); total += len(x)
    ok = x == y and a[k]["heard"] == b[k]["heard"]; same += sum(p == q for p, q in zip(x, y))
    print("same     " if ok else "DIFFERENT", k, len(x), len(y))
    if ok: continue
    if a[k]["heard"] != b[k]["heard"]: print("   heard", a[k]["heard"], "->", b[k]["heard"])
    for n, (p, q) in enumerate(zip(x, y)):
        if p != q:
            for op, i, j, u, v in difflib.SequenceMatcher(None, p, q, autojunk=False).get_opcodes():
                if op != "equal": print(f"   request {n}: …{p[max(0, i - 40):i]}[{p[i:j][:160]}] -> [{q[u:v][:160]}]")
            break
print(f"{same}/{total} requests the same, byte for byte")
