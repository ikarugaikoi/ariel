"""ruler.py <x|y>: one button on an empty picture, moved step by step. Shows whether the place it gives is bent somewhere."""
import asyncio, json, sys
from PIL import ImageDraw, ImageFont
from client import *
AX = sys.argv[1]; FONT = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 22)
T = [fn("click", "点屏幕上的一个地方", x={"type": "integer", "description": "横的位置，0 到 1000"}, y={"type": "integer", "description": "竖的位置，0 到 1000"})]
P = "你在替用户操作电脑，画面就是现在的屏幕。用户有时说话，有时打字。用户要你点什么，就看清楚它在画面的哪里，马上用 click 点它的正中间，只点一次，不要说话。"
async def main():
    out = []
    for i in range(24):
        cx, cy = (70 + i * 77, 520) if AX == "x" else (900, 40 + i * 43)
        im = Image.new("RGB", (1920, 1080), "white"); d = ImageDraw.Draw(im); d.rounded_rectangle((cx - 50, cy - 18, cx + 50, cy + 18), 8, fill="#2563eb"); d.text((cx, cy), "确定", font=FONT, fill="white", anchor="mm")
        b = io.BytesIO(); im.save(b, "JPEG", quality=95)
        r = await session(quiet(4), P, T, pictures=[base64.b64encode(b.getvalue()).decode()], slices=9, typed={1: "用户打字说：点一下“确定”。"}, stop=lambda o, u: bool(o["calls"]))
        try: c = r["calls"][0]["arguments"]; out.append((cx, cy, round(float(c["x"]) * 1.92 - cx), round(float(c["y"]) * 1.08 - cy)))
        except Exception: out.append((cx, cy, None, r["calls"]))
    print(AX, " ".join(f"{x if AX == 'x' else y}:{dx},{dy}" for x, y, dx, dy in out))
asyncio.run(main())
