"""speed.py <label> [seed]: how Qwen4 on port 8000 keeps up with long and many conversations. Text only. Writes <label>.json. QWEN_KEY: the key of the server."""
import json, os, random, statistics as st, sys, threading, time, urllib.request
KEY = os.environ.get("QWEN_KEY", "")
WORDS = "桌面 窗口 按钮 日历 邮件 备忘录 文件 菜单 搜索 视频 播放 打开 关闭 保存 发送 回复 论文 图表 数据 表格 天气 会议 提醒 照片 音乐 设置 屏幕 键盘 鼠标 下载".split()
def text(rng, tokens): return " ".join(rng.choice(WORDS) + str(rng.randrange(1000)) for _ in range(int(tokens / 5.0)))
def ask(messages, out=24):
    body = {"model": "Qwen4-35B-A3B-GSQ-RCO-IQ3_S", "messages": messages, "max_tokens": out, "temperature": 0, "stream": True, "stream_options": {"include_usage": True}, "chat_template_kwargs": {"enable_thinking": False}}
    r = urllib.request.Request("http://127.0.0.1:8000/v1/chat/completions", json.dumps(body).encode(), {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    t = time.time(); first = None; said = ""; use = {}
    with urllib.request.urlopen(r, timeout=600) as f:
        for l in f:
            if not l.startswith(b"data: ") or b"[DONE]" in l: continue
            d = json.loads(l[6:]); use = d.get("usage") or use
            for c in d.get("choices", []):
                s = (c.get("delta") or {}).get("content") or ""
                if s and first is None: first = time.time() - t
                said += s
    return dict(ttft=round(first or time.time() - t, 3), all=round(time.time() - t, 3), input=use.get("prompt_tokens"), cached=(use.get("prompt_tokens_details") or {}).get("cached_tokens"), said=said.strip()[:60])
def talk(seed, steps, each=2200, keep=None):
    rng = random.Random(seed); code = rng.randrange(10000, 99999); m = keep or [{"role": "system", "content": f"记住暗号 {code}。" + text(rng, 5000)}]; rows = []
    for n in range(steps):
        m.append({"role": "user", "content": text(rng, each) + "\n只回答：暗号是多少？"}); a = ask(m); a["ok"] = str(code) in a["said"]; rows.append(a); m.append({"role": "assistant", "content": a["said"] or "-"})
    return m, rows, code
R = {}; S = random.SystemRandom().randrange(10**6) if len(sys.argv) < 3 else int(sys.argv[2])
m, rows, code = talk(S, 30); R["one long job, 30 steps"] = rows
others = [talk(S + k, 12, 4500)[1][-1] for k in range(1, 5)]; R["four other talks"] = others
m.append({"role": "user", "content": "只回答：暗号是多少？"}); a = ask(m); a["ok"] = str(code) in a["said"]; R["back to the first"] = [a]
two = [None, None]
def side(i): two[i] = talk(S + 20 + i, 8)[1]
T = [threading.Thread(target=side, args=(i,)) for i in (0, 1)]; [t.start() for t in T]; [t.join() for t in T]; R["two at once"] = two[0] + two[1]
rng = random.Random(S + 50); big = [{"role": "user", "content": "暗号是 48213。" + text(rng, 145000) + "\n只回答：暗号是多少？"}]; a = ask(big); a["ok"] = "48213" in a["said"]; R["145K cold"] = [a]
json.dump(R, open(sys.argv[1] + ".json", "w"), ensure_ascii=False, indent=0)
for k, r in R.items():
    w = [x["ttft"] for x in r]; print(f"{k:24} n={len(r):2} right {sum(x['ok'] for x in r):2}  first word: median {st.median(w):.2f} s, slowest {max(w):.2f} s   last input {r[-1]['input']}, cached {r[-1]['cached']}")
