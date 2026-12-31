"""exam_wait.py <variants,...> [times]: what the model writes it is waiting for, and whether the quick look then knows it when it sees it"""
from shared import *; import statistics as st
NAMES, N = sys.argv[1].split(","), int((sys.argv[2:] or [1])[0])
ONE = os.environ.get("ONE")  # ONE=1: the quick look sees only the picture of now, as it did at first
async def look(image, until, before):
    async with gate: return await brain.glance(image, until, None if ONE else before)
async def one(t):
    a = await ask(pic(t["id"], "before"), f"最前面：Safari，窗口“{t['title']}”；光标不在输入框里。；开着的应用：Finder、Safari、メール、Claude\n用户说：{t['said']}")
    w = next((c["args"] for c in a.calls if c["name"] == "wait"), None); until = str((w or {}).get("until") or "")
    if not until: return dict(id=t["id"], until=None, got=None, first=[c["name"] for c in a.calls] or a.text[:60])
    return dict(id=t["id"], until=until, got=[await look(pic(t["id"], k), until, pic(t["id"], "before")) for k in ("before", "nearly", "after")])
async def main():
    for n in NAMES:
        wear(n); R = [r for _ in range(N) for r in await asyncio.gather(*(one(t) for t in ALL))]; W = [r for r in R if r["got"]]
        print(f"== {n}: right {sum(r['got'] == [False, False, True] for r in W)}/{len(R)}  no wait {len(R) - len(W)}  missed {sum(not r['got'][2] for r in W)}  too early: before {sum(r['got'][0] for r in W)} nearly {sum(r['got'][1] for r in W)}  length {st.mean(len(r['until']) for r in W):.0f}", flush=True)
        json.dump(R, open(H / f"wait-{n}.json", "w"), ensure_ascii=False, indent=0)
asyncio.run(main())
