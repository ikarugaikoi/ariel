"""ask.py: the second look at the enlarged place, asked in three ways, against targets whose place is known. It starts from the model's own first guess.

SHOTS=<folder>[:<folder>] each with shots/<page>.png, targets.json [{"page", "t": the words on it, "b": [left, top, right, bottom]}, ...] and
first.jsonl, the first guesses in pixels: {"page", "t", "x", "y"} a line. QWEN_URL, QWEN_KEY, QWEN_MODEL: the model server."""
import asyncio, base64, io, json, os, re, statistics as st, sys, time, httpx
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "bench/desktop")); import give_way; give_way.on()
API, MODEL = os.environ.get("QWEN_URL", "http://127.0.0.1:8000"), os.environ.get("QWEN_MODEL", "Qwen4-35B-A3B-GSQ-RCO-IQ3_S")
from PIL import Image
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "src")); from skydive_agent.agent.brain import crop_around, parse_boxes
H = {"Authorization": "Bearer " + os.environ.get("QWEN_KEY", "")}; M = MODEL
SETS = [(d, d + "/first.jsonl") for d in os.environ["SHOTS"].split(":")]
ASK = {
 "as it is": 'Locate every element with text “{}”. Output their bbox coordinates in JSON: [{{"bbox_2d": [x1,y1,x2,y2]}}, ...]',
 "numbers only": 'Locate every element with text “{}”. Output only their bbox coordinates, nothing else, no JSON, one per line: [x1,y1,x2,y2]',
 "short JSON": 'Locate every element with text “{}”. Output only a compact list of bbox coordinates and nothing else: [[x1,y1,x2,y2],...]',
}
url = lambda b: {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}}
async def main(only):
    async with httpx.AsyncClient() as c:
        for D, G in SETS:
            if not os.path.exists(G): print("no", G); continue
            T = json.load(open(D + "/targets.json")); g = {(r["page"], r["t"]): r for r in map(json.loads, open(G))}; pics = {}
            for t in T:
                if t["page"] not in pics:
                    o = io.BytesIO(); im = Image.open(f"{D}/shots/{t['page']}.png").convert("RGB"); im = im if im.width <= 1920 else im.resize((1920, round(im.height * 1920 / im.width)), Image.LANCZOS); im.save(o, "JPEG", quality=80); pics[t["page"]] = o.getvalue()
            for name in only:
                good = near = none = 0; secs = []; toks = []; first_right = sum(1 for t in T if (r := g.get((t["page"], t["t"]))) and r["x"] is not None and t["b"][0] - 2 <= r["x"] <= t["b"][2] + 2 and t["b"][1] - 2 <= r["y"] <= t["b"][3] + 2)
                for t in T:
                    r = g.get((t["page"], t["t"])); x, y = (r["x"] / 1.92, r["y"] / 1.08) if r and r["x"] is not None else (500, 500)
                    piece, (l, tp, w, h) = crop_around(pics[t["page"]], round(x), round(y)); b = dict(model=M, stream=False, max_tokens=160, temperature=0, chat_template_kwargs={"enable_thinking": False}, messages=[{"role": "user", "content": [url(piece), {"type": "text", "text": ASK[name].format(t["t"])}]}])
                    was = give_way.waited; a = (await c.post(API + "/v1/chat/completions", headers=H, json=b, timeout=60)).json(); s = a["choices"][0]["message"]["content"] or ""
                    if give_way.waited == was: secs.append(a["usage"]["total_time"]); toks.append(a["usage"]["completion_tokens"])
                    B = [(l + k[0] / 1000 * w, tp + k[1] / 1000 * h, l + k[2] / 1000 * w, tp + k[3] / 1000 * h) for k in parse_boxes(s)]; none += not B
                    if B:  # as _aim does without macOS: the box the guess is in, else the nearest
                        k = next((k for k in B if k[0] <= x <= k[2] and k[1] <= y <= k[3]), None) or min(B, key=lambda k: abs((k[0] + k[2]) / 2 - x) / 4 + abs((k[1] + k[3]) / 2 - y)); X, Y = (k[0] + k[2]) / 2 * 1.92, (k[1] + k[3]) / 2 * 1.08
                    else: X, Y = x * 1.92, y * 1.08
                    good += t["b"][0] - 2 <= X <= t["b"][2] + 2 and t["b"][1] - 2 <= Y <= t["b"][3] + 2
                print(f"{D[-8:]} {name}: first guess {first_right}, after the look {good} of {len(T)}, no box {none}, {st.mean(secs):.3f}s, {st.mean(toks):.0f} tokens", flush=True)
asyncio.run(main(sys.argv[1:] or list(ASK)))
