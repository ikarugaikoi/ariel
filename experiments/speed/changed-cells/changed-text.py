"""changed-text.py <how many> <setting> [name]: a few characters on the screen have just changed (basket 0 to 1, a price, a time, a state). What do they say now?

Counts the right answers and the OLD answers. The setting goes to setting.txt, which the patched server reads for every picture: how much of the
picture may have changed, how much in all before the whole is read again, tolerance, extra cells left and right, extra cells above and below.
"0 4 0" = the whole picture every time; ours were "0.6 4 8", "0.6 4 8 1 1" and "0.6 4 8 3 1".
SHOTS=<folder> with shots/*.png, 1920x1080, as backgrounds. The server: start-server.sh"""
import asyncio, base64, io, os, random, re, sys, httpx
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "bench/desktop")); import give_way; give_way.on("127.0.0.1:8037")
from PIL import Image, ImageDraw, ImageFont
N, HOW, NAME = int(sys.argv[1]), sys.argv[2], (sys.argv[3:] or ["x"])[0]
D = os.environ["SHOTS"] + "/shots"; URL = "http://127.0.0.1:8037/v1/chat/completions"
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc"; R = random.Random(int(os.environ.get("SEED") or 3)); SHOTS = sorted(f for f in os.listdir(D) if f.endswith(".png"))
num = lambda a, b: R.sample(range(a, b), 2)  # noqa: E731
def kind():
    k = R.randrange(7)
    if k == 0: a, b = num(0, 10); return "カート", f"({a})", f"({b})"
    if k == 1: a, b = num(100, 9900); return "合計", f"¥{a:,}", f"¥{b:,}"
    if k == 2: h = R.randrange(10, 23); a, b = num(10, 59); return "更新", f"{h}:{a}", f"{h}:{b}"
    if k == 3: a, b = R.sample(["未送信", "送信済み", "送信中", "失敗", "保留"], 2); return "状態", a, b
    if k == 4: a, b = num(2, 99); return "進捗", f"{a}%", f"{b}%"
    if k == 5: a, b = R.sample(["牛乳を買う", "電気代を払う", "本を返す", "髪を切る", "母に電話"], 2); return "次の予定", a, b
    a, b = num(1, 30); return "未読", f"{a}件", f"{b}件"
def jpg(im): o = io.BytesIO(); im.save(o, "JPEG", quality=88); return o.getvalue()
part = lambda b: {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}}; tx = lambda s: {"type": "text", "text": s}  # noqa: E731
plain = lambda s: re.sub(r"[\s()（）,，¥￥。“”「」]", "", s)  # noqa: E731
JOBS = []
for n in range(N):
    label, old, new = kind(); size = R.choice((13, 14, 16, 20)); f = ImageFont.truetype(FONT, size); im = Image.open(f"{D}/{SHOTS[n * 7 % len(SHOTS)]}").convert("RGB")
    x, y = R.randrange(20, 1600), R.randrange(40, 940); mark = tuple(os.urandom(3)); two = []  # different every time, or the server would answer from what it remembers
    for v in (old, new):
        p = im.copy(); d = ImageDraw.Draw(p); d.rounded_rectangle((x, y, x + 260, y + size + 22), 8, fill=(255, 255, 255), outline=(120, 120, 120)); d.text((x + 12, y + 9), f"{label}  {v}", font=f, fill=(20, 20, 20)); d.rectangle((3, 1072, 7, 1076), fill=mark); two.append(jpg(p))
    JOBS.append((label, old, new, two))
async def main():
    open("setting.txt", "w").write(HOW + "\n"); right = stale = 0; bad = []; first = []
    async with httpx.AsyncClient() as c:
        b = dict(model="q4t", temperature=0, reasoning_effort="low", chat_template_kwargs={"enable_thinking": True, "reasoning_effort": "low"})
        for label, old, new, (one, two) in JOBS:
            head = [{"role": "system", "content": "你看着屏幕，替用户操作电脑。"}, {"role": "user", "content": [part(one), tx("（刚才的屏幕）")]}]
            await c.post(URL, json={**b, "messages": head, "max_tokens": 1}, timeout=60)
            a = (await c.post(URL, json={**b, "max_tokens": 500, "messages": [*head, {"role": "assistant", "content": "好。"}, {"role": "user", "content": [part(two), tx(f"（现在的屏幕）小框里“{label}”后面写的是什么？只写那几个字。")]}]}, timeout=60)).json()
            said = plain(a["choices"][0]["message"].get("content") or ""); ok = said == plain(new); right += ok; stale += said == plain(old); first.append(a["usage"].get("time_to_first_token") or 0)
            if not ok: bad.append(f"{label}{old}→{new}:{said[:12]}")
    print(f"{NAME} [{HOW}] right {right}/{N}, old answers {stale}, first word {sorted(first)[N // 2]:.2f}s  {bad[:12]}", flush=True)
asyncio.run(main())
