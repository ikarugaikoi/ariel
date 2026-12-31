"""exam_close_look.py: the same question about two pictures, with a little thinking, as it is asked beside the watching. It adds: "what I wrote
was a guess, the words may not fit; when the sense is there it counts"."""
from shared import *; import io, time, statistics as st; from PIL import Image
from skydive_agent.llm.client import payload, words
def sized(b, edge):
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((edge, edge), Image.LANCZOS); o = io.BytesIO(); im.save(o, "JPEG", quality=85); return BR._url(o.getvalue())
tx = lambda s: {"type": "text", "text": s}
async def look(a, b, u):
    q = [tx(f"我在等屏幕变成这样：“{u[:200]}”。这是开始等的时候："), a, tx("这是现在："), b, tx("比一比两张，现在等到了吗？我写的是猜的，字眼可能对不上，意思到了就算；还没完、只差一点、或者变的是别的东西，都算没等到。只回答“是”或“否”。")]
    async with gate: t = time.monotonic(); r = words((await brain.llm.chat(brain.cfg, payload(brain.cfg, [{"role": "user", "content": q}], 1200, thinks="low"), 30.0))["choices"][0]["message"])
    return r.strip().lstrip("“\"「").startswith("是"), time.monotonic() - t
async def main():
    W = [(r["id"], r["until"]) for f in sorted(H.glob("wait-*.json")) for r in json.load(open(f)) if r["until"]]
    for edge in (960, 1920):
        P = {(t["id"], k): sized(pic(t["id"], k), edge) for t in ALL for k in ("before", "nearly", "after")}
        G = [await asyncio.gather(*(look(P[i, "before"], P[i, k], u) for k in ("before", "nearly", "after"))) for i, u in W]; T = [s for x in G for _, s in x]
        print(f"{edge}: right {sum([g[0] for g in x] == [False, False, True] for x in G)}/{len(G)}, missed {sum(not x[2][0] for x in G)}, too early before {sum(x[0][0] for x in G)} nearly {sum(x[1][0] for x in G)}; median {st.median(T):.2f}s"); print("    early", sorted({W[n][0] for n, x in enumerate(G) if x[1][0]}), "missed", sorted({W[n][0] for n, x in enumerate(G) if not x[2][0]}), flush=True)
asyncio.run(main())
