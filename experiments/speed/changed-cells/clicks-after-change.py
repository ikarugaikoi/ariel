"""clicks-after-change.py [how many] [part, e.g. 0/2] [name]: first a screen with a hole in it, then the whole screen: where would you click?

The server decides by itself whether it reads the whole second picture or only what has changed (setting.txt, see start-server.sh).
SHOTS=<folder> with shots/<page>.png (1920x1080) and targets.json: [{"page", "t": the words on it, "b": [left, top, right, bottom]}, ...]
SEED=9 (holes A) or 11 (holes B). CHAIN=6: the screen changes six more times before the question."""
import asyncio, base64, io, json, os, random, sys, httpx
NAME = (sys.argv[3:] or ["x"])[0]; PART = (sys.argv[2:] or ["0/1"])[0].split("/")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "bench/desktop")); import give_way; give_way.on("127.0.0.1:8037")
from PIL import Image, ImageDraw
D = os.environ["SHOTS"]; T = json.load(open(D + "/targets.json")); random.seed(5); T = random.sample(T, int((sys.argv[1:] or ["40"])[0])); URL = "http://127.0.0.1:8037/v1/chat/completions"
def jpg(im): o = io.BytesIO(); im.save(o, "JPEG", quality=88); return o.getvalue()
def part(b): return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}}
TOOL = [{"type": "function", "function": {"name": "click", "description": "点屏幕上的一个东西", "parameters": {"type": "object", "properties": {"x": {"type": "number", "description": "横坐标"}, "y": {"type": "number", "description": "纵坐标"}, "what": {"type": "string"}}, "required": ["x", "y", "what"]}}}]
SYS = "你看着屏幕，替用户操作电脑。坐标是 0 到 1000 的相对值：左上角 0,0，右下角 1000,1000。"; tx = lambda s: {"type": "text", "text": s}
K = random.Random(int((os.environ.get("SEED") or 9))); NEW = []
for t in T:   # every target gets a page of its own: the same small dot on both pictures
    im = Image.open(f"{D}/shots/{t['page']}.png").convert("RGB"); px, py = K.randrange(8, 1900), K.randrange(1000, 1070); ImageDraw.Draw(im).rectangle((px, py, px + 4, py + 4), fill=tuple(K.randrange(256) for _ in range(3)))
    l, tp, r, b = t["b"]; w, h = K.choice(((12, 6), (20, 8), (30, 10), (16, 14), (40, 16))); c0 = max(0, min(60 - w, int((l + r) / 64) - K.randrange(2, w - 2))); r0 = max(0, min(34 - h, int((tp + b) / 64) - K.randrange(1, h - 1)))
    hole = im.copy(); ImageDraw.Draw(hole).rectangle((c0 * 32, r0 * 31.76, (c0 + w) * 32, (r0 + h) * 31.76), fill=(236, 236, 236)); NEW.append((t, jpg(im), jpg(hole), None, None))
JOBS = NEW[int(PART[0])::int(PART[1])]
async def main():
    async with httpx.AsyncClient() as c:
        G, F, bad = [], [], []
        for t, full, hole, box, _ in JOBS:
            first = [{"role": "system", "content": SYS}, {"role": "user", "content": [part(hole), tx("等它显示出来，就告诉我。")]}]; b = dict(model="q4t", tools=TOOL, temperature=0, reasoning_effort="low", chat_template_kwargs={"enable_thinking": True, "reasoning_effort": "low"})
            await c.post(URL, json={**b, "messages": first, "max_tokens": 1}, timeout=60)
            N = random.Random(t["t"])
            for k in range(int(os.environ.get("CHAIN") or 0)):   # the screen changes a few more times: something moves in the corner, bits change elsewhere, and it all goes back
                im = Image.open(io.BytesIO(hole)).convert("RGB"); dr = ImageDraw.Draw(im)
                for _ in range(3): x0, y0 = N.randrange(0, 1700), N.randrange(40, 960); dr.rectangle((x0, y0, x0 + N.randrange(30, 220), y0 + N.randrange(16, 110)), fill=tuple(N.randrange(256) for _ in range(3)))
                dr.ellipse((1700 + 10 * k, 800, 1860, 1040 - 8 * k), fill=(200, 180, 90)); dr.text((1850, 5), f"15:{k:02}", fill=(0, 0, 0))
                await c.post(URL, json={**b, "messages": [first[0], {"role": "user", "content": [part(jpg(im)), tx("看一下。")]}], "max_tokens": 1}, timeout=60)
            a = (await c.post(URL, json={**b, "max_tokens": 600, "messages": [*first, {"role": "assistant", "content": "好。"}, {"role": "user", "content": [part(full), tx(f"（现在的屏幕）点一下“{t['t']}”。")]}]}, timeout=60)).json(); l, tp, r, d = t["b"]
            try: g = json.loads(a["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]); x, y = float(g["x"]) * 1.92, float(g["y"]) * 1.08; ok = l - 2 <= x <= r + 2 and tp - 2 <= y <= d + 2; G.append(ok)
            except Exception: ok = None; G.append(False)
            if not ok: bad.append((t["t"][:14], ok, a["choices"][0]["message"].get("content")))
    open(f"{NAME}-{PART[0]}.json", "w").write(json.dumps([[j[0]["page"], j[0]["t"], bool(g)] for j, g in zip(JOBS, G)], ensure_ascii=False)); print(f"right {sum(G)}/{len(G)}", [x[0] for x in bad])
asyncio.run(main())
