"""click_forms.py <url> <model> <out.json> [ours|point|own|ownsys] [low|none] [every n-th]: one click on each target, two requests at a time.
FORMS=<folder with targets.json and shots/ (../prompt-length/collect_targets.py makes one); for own and ownsys also Venus's tools.json and system.txt, from its model page>"""
import asyncio, base64, io, json, sys, time, statistics as st, httpx, os
from PIL import Image
sys.path.insert(0, os.path.abspath(__file__ + "/../../../../bench/desktop")); import give_way
URL, MODEL, OUT = sys.argv[1:4]; HOW = (sys.argv[4:] or ["ours"])[0]; THINK = (sys.argv[5:] or ["low"])[0]; HERE = os.environ["FORMS"] + "/"; PART = int((sys.argv[6:] or [1])[0]); give_way.on(URL.split("//")[1].split("/")[0]); D = os.environ["FORMS"]; H = {"Authorization": "Bearer " + os.environ.get("LLM_KEY", "")}
fn = lambda n, d, **p: {"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": p, "required": list(p)}}}
T = [fn("click", "点屏幕上的一个地方", x={"type": "integer", "description": "横的位置，0 到 1000"}, y={"type": "integer", "description": "竖的位置，0 到 1000"})]
SYS = "你在替用户操作电脑，画面就是现在的屏幕。用户要你点什么，就看清楚它在画面的哪里，马上用 click 点它的正中间，只点一次，不要说话。"
if HOW in ("own", "ownsys"):  # its own way to click: Click(point=[x, y]), 0..999
    T = json.load(open(HERE + "tools.json")); SYS = open(HERE + "system.txt").read() if HOW == "ownsys" else SYS.replace("click", "Click")
if HOW == "point": T = [{"type": "function", "function": {"name": "click", "description": "点屏幕上的一个地方", "parameters": {"type": "object", "properties": {"point": {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 999}, "minItems": 2, "maxItems": 2, "description": "[x, y] on the full screenshot, normalized to 0..999 inclusive."}}, "required": ["point"]}}}]
def jpg(p): b = io.BytesIO(); Image.open(p).convert("RGB").save(b, "JPEG", quality=90); return base64.b64encode(b.getvalue()).decode()
async def main():
    pics, gate, R = {}, asyncio.Semaphore(2), []
    async with httpx.AsyncClient(timeout=90) as c:
        async def one(t):
            b = pics.get(t["page"]) or pics.setdefault(t["page"], jpg(f"{D}/shots/{t['page']}.png"))
            body = dict(model=MODEL, max_tokens=600, temperature=0, tools=T, **(dict(reasoning_effort=THINK, chat_template_kwargs={"enable_thinking": True, "reasoning_effort": THINK}) if THINK != "none" else dict(chat_template_kwargs={"enable_thinking": False})), messages=[{"role": "system", "content": SYS},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b}}, {"type": "text", "text": f"点一下“{t['t']}”。"}]}])
            async with gate: a0 = time.time(); r = (await c.post(URL + "/chat/completions", json=body, headers=H)).json(); s = time.time() - a0
            L, Tp, Rr, B = t["b"]; hit, said = False, None
            try:
                a = json.loads(r["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]); a = dict(zip("xy", a["point"])) if "point" in a else {"x": a["x"][0], "y": a["x"][1]} if isinstance(a.get("x"), list) else a
                x, y = float(a["x"]) * 1.92, float(a["y"]) * 1.08; hit = L - 2 <= x <= Rr + 2 and Tp - 2 <= y <= B + 2; said = [round(x - (L + Rr) / 2), round(y - (Tp + B) / 2)]
            except Exception: said = json.dumps(r.get("choices", r), ensure_ascii=False)[:160]
            R.append((hit, s, t["page"], t["t"], said, r.get("usage", {}).get("completion_tokens", 0)))
        await asyncio.gather(*map(one, json.load(open(D + "/targets.json"))[::PART]))
    json.dump(R, open(OUT, "w"), ensure_ascii=False); print(f"{MODEL} {HOW} {THINK}: right {sum(r[0] for r in R)}/{len(R)}, median {st.median(r[1] for r in R):.2f}s, tokens {st.mean(r[5] for r in R):.0f}, no click {sum(isinstance(r[4], str) for r in R)}"); print([r[2:5] for r in R if not r[0]][:6])
asyncio.run(main())
