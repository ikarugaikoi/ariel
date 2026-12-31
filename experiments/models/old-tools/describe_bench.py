"""Clicking by description, on made-up screens that belong to no real app. Nothing on the Mac is touched.

Run: PYTHONPATH=src .venv/bin/python tools/describe_bench.py now|words|closer [cases] [seed]
"""
import asyncio, base64, io, json, random, re, statistics as st, sys, time
from PIL import Image, ImageDraw, ImageFont
from skydive_agent.agent.prompts import build_system_prompt
from skydive_agent.agent.runtime import voice_prompt
from skydive_agent.config import load_config
from skydive_agent.context.memory import SharedKVCacheMemory32K as Mem
from skydive_agent.llm.client import UnifiedDualModeLLM
from skydive_agent.types import ScreenFrame

CJK = "/System/Library/Fonts/Hiragino Sans GB.ttc"
SYM = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
W, H = 1920, 1080
NAMES = "王芳 李雷 陈静 赵磊 孙悦 周凯 吴敏 郑洁 冯涛 蒋欣 沈浩 韩梅".split()
THINGS = "季度预算 旅行照片 会议纪要 实验数据 购物清单 读书笔记 房租合同 菜谱合集 毕业论文 健身计划 发票汇总 课程表".split()
GOODS = "台灯 键盘 雨伞 背包 水壶 耳机 拖鞋 闹钟 毛毯 相框 花瓶 雨衣".split()
MARKS = [("●", (230, 60, 50), "红点"), ("●", (60, 130, 240), "蓝点"), ("●", (150, 150, 150), "灰点"), ("★", (240, 180, 30), "星星"), ("✓", (40, 160, 80), "勾"), ("!", (220, 40, 40), "感叹号"), ("▲", (120, 80, 200), "三角")]


def make(seed: int):
    """(picture, what the user says, box of the right thing)"""
    r = random.Random(seed)
    f, small, sym = ImageFont.truetype(CJK, r.choice((19, 21, 24))), ImageFont.truetype(CJK, 17), ImageFont.truetype(SYM, r.choice((15, 18, 21)))
    dark = r.random() < .3
    bg, ink, line = ((32, 34, 38), (225, 225, 228), (62, 65, 72)) if dark else ((250, 250, 251), (35, 36, 40), (222, 224, 228))
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    x0, y0, n, step, wide = r.randrange(40, 1000), r.randrange(80, 260), r.randrange(6, 11), r.choice((40, 48, 58)), r.choice((360, 460, 620))
    for k in range(5):  # something else on the screen
        d.text((x0 + wide + 60 if x0 < 900 else 60, 90 + 42 * k), r.choice(THINGS) + r.choice(("已更新", "正在同步", "没有变化")), font=small, fill=line if dark else (150, 152, 158))
    kind = ("mark", "place", "price", "row", "state")[seed % 5]
    items = r.sample({"price": GOODS, "row": NAMES}.get(kind, THINGS), n)
    rows = [(x0, y0 + i * step, x0 + wide, y0 + i * step + step - 4) for i in range(n)]
    pick = r.randrange(n)
    said, box = "", rows[pick]
    prices = r.sample(range(19, 999), n)
    chosen = r.sample(MARKS, min(4, len(MARKS)))
    where = r.sample(range(n), 4)
    if kind == "state":
        d.rounded_rectangle(rows[pick], 8, fill=(60, 90, 150) if dark else (205, 222, 250))
    for i, (l, t, rr, b) in enumerate(rows):
        d.line((l, b + 2, rr, b + 2), fill=line)
        d.text((l + 14, (t + b) / 2), items[i], font=f, fill=ink, anchor="lm")
        if kind == "mark" and i in where:
            s, c, _ = chosen[where.index(i)]
            d.text((rr - 26, (t + b) / 2), s, font=sym, fill=c, anchor="mm")
        if kind == "price":
            d.text((rr - 16, (t + b) / 2), f"¥{prices[i]}", font=f, fill=ink, anchor="rm")
        if kind == "row":
            for j, word in enumerate(("删除", "编辑")):
                q = (rr - 70 - 80 * j, t + 5, rr - 8 - 80 * j, b - 5)
                d.rounded_rectangle(q, 6, outline=line)
                d.text(((q[0] + q[2]) / 2, (q[1] + q[3]) / 2), word, font=small, fill=ink, anchor="mm")
                if i == pick and word == ("删除", "编辑")[seed // 5 % 2]:
                    box, said = q, f"点一下{items[i]}那一行的{word}"
    if kind == "mark":
        k = r.randrange(4)
        box, said = rows[where[k]], f"点一下旁边有{chosen[k][2]}的那个"
    elif kind == "place":
        i, said = r.choice(((0, "点一下最上面那个"), (n - 1, "点一下最下面那个"), (1, "点一下列表里第二个"), (n - 2, "点一下倒数第二个"), (2, "点一下列表里第三个")))
        box = rows[i]
    elif kind == "price":
        dear = r.random() < .5
        box, said = rows[prices.index((max if dear else min)(prices))], f"点一下最{'贵' if dear else '便宜'}的那个"
    elif kind == "state":
        said = f"点一下选中的那个{r.choice(('下面', '上面'))}一个" if 0 < pick < n - 1 else "点一下选中的那个"
        box = rows[pick + (1 if "下面" in said else -1 if "上面" in said else 0)]
    return im, said, box, kind


cfg = load_config("config.toml")
llm = UnifiedDualModeLLM(cfg.llm)


def part(im, q=85):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}


async def locate(view, said):
    p = llm.build_fast_action_payload([{"role": "user", "content": [part(view), {"type": "text", "text":
        f"The user says: “{said}”. Locate the one thing to click. Output its bbox coordinates in JSON: [{{\"bbox_2d\": [x1,y1,x2,y2]}}]. If it is not there, output []."}]}])
    p.update(stream=False, max_tokens=90, temperature=0)
    p.pop("stream_options", None)
    res = await llm._client.post(llm._endpoint(), headers=llm._headers(), json=p, timeout=15)
    m = re.search(r"\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]", res.json()["choices"][0]["message"].get("content") or "")
    return tuple(map(int, m.groups())) if m else None


async def answer(how, im, said):
    if how in ("now", "closer"):
        m = Mem(build_system_prompt("macos", coord_space="normalized"), cfg.context)
        m.append_user(voice_prompt(said, 15), frame=ScreenFrame(jpeg_bytes=base64.b64decode(part(im)["image_url"]["url"].split(",")[1]), width=W, height=H))
        out = "".join([x async for x in llm.stream_fast_action(m.messages())])
        g = re.search(r"click\s+(\d+)\s+(\d+)", out)
        at = (int(g[1]) * W / 1000, int(g[2]) * H / 1000) if g else None
    else:
        q = await locate(im, said)
        at = ((q[0] + q[2]) / 2000 * W, (q[1] + q[3]) / 2000 * H) if q else None
    if at and how in ("words", "closer"):  # a second look, enlarged, at the neighbourhood
        w, h = W * .4, H * .4
        l, t = max(0, min(W - w, at[0] - w / 2)), max(0, min(H - h, at[1] - h / 2))
        q = await locate(im.crop((round(l), round(t), round(l + w), round(t + h))).resize((1536, 864), Image.LANCZOS), said)
        if q:
            at = (l + (q[0] + q[2]) / 2000 * w, t + (q[1] + q[3]) / 2000 * h)
    return at


async def main():
    how, cases, seed = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 40, int(sys.argv[3]) if len(sys.argv) > 3 else 100
    good, by, ts, wrong = 0, {}, [], []
    only = sys.argv[4].split(",") if len(sys.argv) > 4 else None
    ks = [k for k in range(seed, seed + 5 * cases) if not only or ("mark", "place", "price", "row", "state")[k % 5] in only][:cases]
    for k in ks:
        im, said, box, kind = make(k)
        t = time.perf_counter()
        at = await answer(how, im, said)
        ts.append(time.perf_counter() - t)
        ok = bool(at) and box[0] <= at[0] <= box[2] and box[1] <= at[1] <= box[3]
        good += ok
        by.setdefault(kind, []).append(ok)
        if not ok:
            wrong.append(said)
    print(f"{how}: {good}/{cases}  {({k: f'{sum(v)}/{len(v)}' for k, v in by.items()})}  median {st.median(ts):.2f}s  wrong: {wrong[:8]}")
if __name__ == "__main__":
    asyncio.run(main())
