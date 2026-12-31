"""qwen_eyes.py <folder with targets.json and shots/> <out.jsonl>: the same places, pictures and words with Qwen4, thinking low. LLM_API, LLM_KEY: its server"""
import asyncio, sys, os, statistics as st, httpx
from client import *
API = os.environ.get('LLM_API', 'http://127.0.0.1:8000')
D, OUT = sys.argv[1], sys.argv[2]; TT = json.load(open(D + "/targets.json")); H = {"Authorization": "Bearer " + os.environ.get("LLM_KEY", "")}
T = [fn("click", "点屏幕上的一个地方", x={"type": "integer", "description": "横的位置，0 到 1000"}, y={"type": "integer", "description": "竖的位置，0 到 1000"})]
F = pathlib.Path(OUT); DONE = {(r := json.loads(l))["page"] + r["t"] for l in open(F)} if F.exists() else set()
async def main():
    pics = {}; gate = asyncio.Semaphore(2)
    async with httpx.AsyncClient(timeout=60) as c:
        async def one(t):
            if t["page"] + t["t"] in DONE: return
            b = pics.setdefault(t["page"], jpg(D + f"/shots/{t['page']}.png", 1920))
            body = dict(model="Qwen4-35B-A3B-GSQ-RCO-IQ3_S", max_tokens=600, temperature=0, tools=T, reasoning_effort="low", chat_template_kwargs={"enable_thinking": True}, messages=[{"role": "system", "content": "你在替用户操作电脑，画面就是现在的屏幕。用户要你点什么，就看清楚它在画面的哪里，马上用 click 点它的正中间，只点一次，不要说话。"},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b}}, {"type": "text", "text": f"点一下“{t['t']}”。"}]}])
            async with gate:
              for turn in range(4):
                try: r = (await c.post(API + "/v1/chat/completions", json=body, headers=H, timeout=120)).json(); break
                except httpx.HTTPError as e: print("again", type(e).__name__, flush=True); await asyncio.sleep(3)
            L, Tp, R, B = t["b"]; hit = False; d = None
            try:
                a = json.loads(r["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]); a = {"x": a["x"][0], "y": a["x"][1]} if isinstance(a.get("x"), list) else a; X, Y = float(a["x"]) * 1.92, float(a["y"]) * 1.08
                hit = L - 2 <= X <= R + 2 and Tp - 2 <= Y <= B + 2; d = [round(X - (L + R) / 2), round(Y - (Tp + B) / 2)]
            except Exception: print(t["t"], json.dumps(r.get("choices", r), ensure_ascii=False)[:300])
            print(json.dumps(dict(page=t['page'], t=t['t'], x=X if d else None, y=Y if d else None), ensure_ascii=False), file=open(F, 'a'), flush=True)
        await asyncio.gather(*map(one, TT))
asyncio.run(main())
