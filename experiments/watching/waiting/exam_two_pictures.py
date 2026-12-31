"""exam_two_pictures.py: four ways to ask the quick question about two pictures (how it was when the waiting began, how it is now), over all
that exam_wait.py wrote into wait-*.json. A in English: "I am waiting for the screen to become like this: '...'. This is when the waiting
began: [picture] This is now: [picture] Has it come? Answer only yes or no." B adds "nearly, or something else that changed, does not count" (used)."""
from shared import *; import io, time, statistics as st; from PIL import Image
def small(b):
    im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((960, 960), Image.BILINEAR); o = io.BytesIO(); im.save(o, "JPEG", quality=80); return BR._url(o.getvalue())
PIC = {(t["id"], k): small(pic(t["id"], k)) for t in ALL for k in ("before", "nearly", "after")}
tx = lambda s: {"type": "text", "text": s}
HEAD = lambda a, b, u: [tx(f"我在等屏幕变成这样：“{u}”。这是开始等的时候："), a, tx("这是现在："), b]
Q = {"A": lambda a, b, u: HEAD(a, b, u) + [tx("现在等到了吗？只回答“是”或“否”。")],
     "B": lambda a, b, u: HEAD(a, b, u) + [tx("现在等到了吗？还差一点、或者变的是别的东西，都算没等到。只回答“是”或“否”。")],
     "C": lambda a, b, u: HEAD(a, b, u) + [tx("现在已经是我等的那样了吗？还在进行、只差一点、变的是别的东西，都不算。只回答“是”或“否”。")],
     "D": lambda a, b, u: HEAD(a, b, u) + [tx("我等的事现在真的发生了吗？还没完、或者是别的事，就回答“否”。只回答“是”或“否”。")]}
async def look(q, a, b, u):
    async with gate: t = time.monotonic(); r = await brain.llm.short(brain.cfg, [{"role": "user", "content": Q[q](a, b, u[:200])}], 3)
    return r.strip().lstrip("“\"「").startswith("是"), time.monotonic() - t
async def main():
    W = [(r["id"], r["until"]) for f in sorted(H.glob("wait-*.json")) for r in json.load(open(f)) if r["until"]]
    for q in Q:
        G = [await asyncio.gather(*(look(q, PIC[i, "before"], PIC[i, k], u) for k in ("before", "nearly", "after"))) for i, u in W]
        ok = sum([g[0] for g in x] == [False, False, True] for x in G); T = [s for x in G for _, s in x]
        print(f"{q}: right {ok}/{len(G)}, missed {sum(not x[2][0] for x in G)}, too early before {sum(x[0][0] for x in G)} nearly {sum(x[1][0] for x in G)}; median {st.median(T):.2f}s", flush=True); print("     early:", sorted({W[n][0] for n, x in enumerate(G) if x[1][0]}), "missed:", sorted({W[n][0] for n, x in enumerate(G) if not x[2][0]}))
asyncio.run(main())
