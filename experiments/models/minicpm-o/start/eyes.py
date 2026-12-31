"""eyes.py <targets.json> <picture folder> <out.jsonl> [shard k/n]   where on the 1920x1080 picture is this text? (the request comes as typed text)"""
import asyncio, re, sys
from client import *
T0, shots, out = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2]), sys.argv[3]; k, n = map(int, (sys.argv[4] if len(sys.argv) > 4 else "0/1").split("/"))
T = [fn("click", "点屏幕上的一个地方", point={"type": "string", "description": "它正中间的位置，写成 x,y，各是 0 到 1000 的整数，例如 512,300"})]
P = "你在替用户操作电脑，画面就是现在的屏幕。用户有时说话，有时打字。用户要你点什么，就看清楚它在画面的哪里，用 click 点它，只点一次，不要说话。画面上有几处相像的字时，先核对整行，选跟用户说的完全一样的那一处。"
async def main():
    pics, f = {}, open(out, "a")
    for j, t in enumerate(T0):
        if j % n != k: continue
        b = pics.setdefault(t["page"], jpg(shots / f"{t['page']}.png", 1920))
        r = await session(quiet(6), P, T, pictures=[b], slices=9, typed={1: f"用户打字说：点一下“{t['t']}”。"}, stop=lambda o, u: bool(o["calls"]))
        c = (r["calls"] or [{}])[0]; v = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str((c.get("arguments") or {}).get("point", "")))]
        print(json.dumps(dict(page=t["page"], t=t["t"], x=v[0] * 1.92 if len(v) > 1 else None, y=v[1] * 1.08 if len(v) > 1 else None, ms=r["ms"], error=c.get("error")), ensure_ascii=False), file=f, flush=True)
asyncio.run(main())
