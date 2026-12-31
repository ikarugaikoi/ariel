"""The same page and the same target, asked with and without an earlier picture of another size: how often is it hit, and how far off is it?

SHOTS=<folder> with shots/<page>.png (1920 wide) and targets.json: [{"page", "t": the words on it, "b": [left, top, right, bottom]}, ...]
QWEN_URL, QWEN_KEY, QWEN_MODEL: the model server."""
import asyncio, base64, io, json, os, statistics as st, sys, httpx, random
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "bench/desktop")); import give_way; give_way.on()
API, MODEL = os.environ.get("QWEN_URL", "http://127.0.0.1:8000"), os.environ.get("QWEN_MODEL", "Qwen4-35B-A3B-GSQ-RCO-IQ3_S")
from PIL import Image
D = os.environ["SHOTS"]; H = {"Authorization": "Bearer " + os.environ.get("QWEN_KEY", "")}; T = json.load(open(D + "/targets.json")); random.seed(3); T = random.sample(T, 60); PAGES = sorted({t["page"] for t in T})
def pic(page, w):
    im = Image.open(f"{D}/shots/{page}.png").convert("RGB"); im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS) if im.width != w else im; o = io.BytesIO(); im.save(o, "JPEG", quality=88); return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(o.getvalue()).decode()}}
TOOL = [{"type": "function", "function": {"name": "click", "description": "点屏幕上的一个东西", "parameters": {"type": "object", "properties": {"x": {"type": "number", "description": "横坐标"}, "y": {"type": "number", "description": "纵坐标"}, "what": {"type": "string"}}, "required": ["x", "y", "what"]}}}]
SYS = "你看着屏幕，替用户操作电脑。坐标是 0 到 1000 的相对值：左上角 0,0，右下角 1000,1000。"
tx = lambda s: {"type": "text", "text": s}
async def main():
    gate = asyncio.Semaphore(3)
    async with httpx.AsyncClient() as c:
        async def one(t, before, now):
            other = PAGES[(PAGES.index(t["page"]) + 1) % len(PAGES)]; m = [{"role": "system", "content": SYS}]
            if before: m += [{"role": "user", "content": [pic(other, before), tx("看一下。")]}, {"role": "assistant", "content": "看到了。"}]
            m += [{"role": "user", "content": [pic(t["page"], now), tx(f"点一下“{t['t']}”。")]}]
            async with gate: a = (await c.post(API + "/v1/chat/completions", headers=H, json=dict(model=MODEL, messages=m, tools=TOOL, max_tokens=600, temperature=0, reasoning_effort="low", chat_template_kwargs={"enable_thinking": True, "reasoning_effort": "low"}), timeout=90)).json()
            try: g = json.loads(a["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]); x, y = float(g["x"]) * 1.92, float(g["y"]) * 1.08
            except Exception: return None
            l, tp, r, b = t["b"]; return l - 2 <= x <= r + 2 and tp - 2 <= y <= b + 2, x - (l + r) / 2, y - (tp + b) / 2, (tp + b) / 2
        for before, now in ((0, 1920), (0, 1280), (1920, 1920), (1920, 1280), (1280, 1920), (1280, 1280), (960, 1280)):
            R = await asyncio.gather(*(one(t, before, now) for t in T)); G = [r for r in R if r]
            off = [r for r in G if abs(r[2]) > 25]; ratio = [ (r[2] + r[3]) / r[3] for r in off if r[3] > 80]
            print(f"before {before or '-':>4} now {now}: right {sum(r[0] for r in G)}/60, no click {60-len(G)}, x off >25px {sum(abs(r[1])>25 for r in G)}, y off >25px {len(off)}, their y / true y {[round(z,2) for z in ratio][:12]}", flush=True)
asyncio.run(main())
