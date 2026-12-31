"""pass-on.py <wordings,…> [half 0/1/all] [times]: what it writes to the other one, with the chat open before it"""
from shared import *; import collections
NAMES, HALF, N = sys.argv[1].split(","), (sys.argv[2:] or ["0"])[0], int((sys.argv[3:] or [1])[0]); ALL = json.load(open(H / "sentences.json"))
ITEMS = ALL if HALF == "all" else ALL[int(HALF)::2]
async def one(t, v):
    app = "Claude，窗口“Claude”" if "claude" in t["to"].lower() else f"LINE，窗口“LINE - {t['to']}”"
    a = await ask((H / "pictures" / f"chat-{t['to']}.jpg").read_bytes(), f"最前面：{app}；光标在一个输入框里，框是空的。；开着的应用：Finder、LINE、Safari、Claude\n用户说：{t['said']}" + (v.get("tail", "") if "你" in t["said"] else ""))
    w = next((str(c["args"].get("text") or "") for c in a.calls if c["name"] == "type"), None)
    ok = w is not None and all(re.search(m, w) for m in t["must"]) and not any(re.search(m, w) for m in t["mustnot"]); return dict(id=t["id"], kind=t["kind"], ok=ok, said=t["said"], wrote=w, first=None if w else ([c["name"] for c in a.calls] or a.text[:60]))
async def main():
    for n in NAMES:
        v = wear(n); R = [r for _ in range(N) for r in await asyncio.gather(*(one(t, v) for t in ITEMS))]; c = collections.Counter((r["kind"], r["ok"]) for r in R)
        print(f"== {n}: {sum(r['ok'] for r in R)}/{len(R)}  " + "  ".join(f"{k} {c[k, True]}/{c[k, True] + c[k, False]}" for k in ("ariel", "other", "mixed")) + f"  wrote nothing {sum(r['wrote'] is None for r in R)}", flush=True)
        json.dump(R, open(H / f"new-{n}-{HALF}.json", "w"), ensure_ascii=False, indent=0)
asyncio.run(main())
