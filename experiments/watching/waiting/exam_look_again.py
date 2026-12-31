"""exam_look_again.py: handing back (tried and dropped). The quick look did not know it; shown the new screen, does the model itself go on when it
has come, and wait on when it has not?"""
from shared import *
async def one(t):
    first = BR.Turn("user", f"最前面：Safari，窗口“{t['title']}”；光标不在输入框里。；开着的应用：Finder、Safari、メール、Claude\n用户说：{t['said']}", pic(t["id"], "before"))
    async with gate: a = await brain.ask([first])
    w = next((c for c in a.calls if c["name"] == "wait"), None)
    if not w: return t["id"], None
    out = {}
    for k in ("nearly", "after"):
        a.calls = [w]; tell = BR.Turn("tool", image=pic(t["id"], k), results=[(w["id"], f"屏幕变了，又停住了，拿不准是不是你在等的样子（“{str(w['args'].get('until') or '')[:60]}”）。你自己看：到了就接着做，没到就再等。\n最前面：Safari，窗口“{t['title']}”；光标不在输入框里。")])
        async with gate: b = await brain.ask([first, a, tell])
        out[k] = "waits" if any(c["name"] == "wait" for c in b.calls) else [c["name"] for c in b.calls] or b.text[:60]
    return t["id"], out
async def main():
    R = await asyncio.gather(*map(one, ALL)); W = [(i, o) for i, o in R if o]
    print(f"waits on when nearly {sum(o['nearly'] == 'waits' for _, o in W)}/{len(W)}, goes on when it has come {sum(o['after'] != 'waits' for _, o in W)}/{len(W)}")
    for i, o in W:
        if o["nearly"] != "waits" or o["after"] == "waits": print("  ", i, o)
asyncio.run(main())
