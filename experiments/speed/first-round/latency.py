"""End-to-end latency judge. Real VAD, speech models, session, runtime, gate rules and local LLM; the desktop is simulated.

    PYTHONPATH=<a checkout of that time>/src python latency.py [repeats=3] [out.json]      (needs its config.toml: CONFIG=<file>)

What the user feels, in seconds (audio is streamed in real time, as the Mac app does):
  caption = starts speaking -> first live words shown
  lag     = time between updates of the live words while speaking
  text    = last audible sample -> the finished sentence shown
  act     = last audible sample -> first command that reaches the desktop
  total   = last audible sample -> task reported finished (secondary)
Nothing on the real Mac is clicked, typed, opened or captured.
"""
import os
os.environ.setdefault("SKYDIVE_ALLOWED_HOSTS", "testserver")  # Starlette's test client
import io, json, re, statistics as st, subprocess, sys, tempfile, threading, time, wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from starlette.testclient import TestClient

HERE = Path(__file__).resolve().parent
from skydive_agent.actions import local_guard as g
from skydive_agent.agent.runtime import SkyDiveRuntime
from skydive_agent.api.server import create_app
from skydive_agent.api.skydive_session import MEDIA_HEADER
from skydive_agent.config import load_config
from skydive_agent.context.history_store import HistoryStore

W, H = 1920, 1080
BUSY = os.environ.get("STILL") != "1"  # STILL=1: the old motionless desk
import Quartz
MAIN = 1  # a pretend display: the sandbox cannot see the real one
Quartz.CGDisplayBounds = lambda _id: Quartz.CGRectMake(0, 0, W, H)
CAPTURE_S = 0.06   # what one on-demand screenshot costs the Mac app (assumed, the same for every version)
EXECUTE_S = 0.03   # one click / typing (assumed)
FONT = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 26)
INPUT, SEND, GROUP = (470, 900, 1690, 1040), (1700, 975, 1820, 1025), (0, 130, 420, 210)


class Desk:
    """A chat window or a public web page that reacts to commands."""
    def __init__(self, page):
        self.page, self.draft, self.chat, self.sent, self.focus, self.log = page, "明天下午三点见" if page == "chat+draft" else "", "小明", [], False, []

    def jpeg(self):
        if self.page != "chat" and self.page != "chat+draft":
            im = Image.open(HERE / "shots" / f"{self.page}.png").convert("RGB").resize((W, H), Image.LANCZOS)
            if self.log:
                im = im.transform((W, H), Image.AFFINE, (1, 0, 0, 0, 1, 300))
        else:
            im = Image.new("RGB", (W, H), "#f4f5f7"); d = ImageDraw.Draw(im)
            d.rectangle((0, 0, 420, H), fill="#e6e8ec")
            for i, n in enumerate(["小明", "项目群", "妈妈"]):
                if n == self.chat: d.rectangle((0, 40 + i * 90, 420, 120 + i * 90), fill="#cfd8ea")
                d.text((40, 60 + i * 90), n, font=FONT, fill="#222")
            d.text((470, 40), self.chat, font=FONT, fill="#111")
            d.rounded_rectangle((470, 140, 900, 210), 16, fill="white"); d.text((495, 158), "明天几点见？", font=FONT, fill="#222")
            for i, m in enumerate(self.sent): d.text((1300, 260 + i * 60), m, font=FONT, fill="#2f7cf6")
            d.rounded_rectangle((470, 900, 1840, 1040), 16, fill="white", outline="#2f7cf6" if self.focus else "#c8ccd2")
            d.text((495, 925), self.draft or "输入消息…", font=FONT, fill="#111" if self.draft else "#999")
            d.rounded_rectangle(SEND, 12, fill="#2f7cf6"); d.text((1733, 985), "发送", font=FONT, fill="white")
        if BUSY:  # a real desk is never still: a ticking clock, an animated figure, a chat scrolling elsewhere
            self.tick = getattr(self, "tick", 0) + 1; d = ImageDraw.Draw(im); k = self.tick
            d.rectangle((1700, 0, W, 34), fill="#ddd"); d.text((1720, 2), f"23:{k // 60 % 60:02d}:{k % 60:02d}", font=FONT, fill="#111")
            d.ellipse((1500 + k * 17 % 90, 330 + k * 29 % 60, 1660 + k * 17 % 90, 560 + k * 29 % 60), fill="#c98bd0")
            for i in range(4): d.rectangle((1240, 600 + i * 30, 1240 + (k * 53 + i * 97) % 420, 618 + i * 30), fill="#9aa6b8")
        b = io.BytesIO(); im.save(b, "JPEG", quality=80); return b.getvalue()

    def do(self, line):
        self.log.append(line)
        if m := re.match(r"\w*click (\d+) (\d+)", line):
            x, y = int(m[1]), int(m[2]); hit = lambda r: r[0] <= x <= r[2] and r[1] <= y <= r[3]
            if self.page.startswith("chat"):
                if hit(SEND) and self.draft: self.sent.append(self.draft); self.draft = ""
                elif hit(INPUT): self.focus = True
                elif hit(GROUP): self.chat = "项目群"
        elif m := re.match(r'type "?(.*?)"?$', line, re.S):
            if self.focus or self.page == "chat+draft": self.draft += m[1]


TARGETS = {(t["page"], t["t"]): t["b"] for t in json.load(open(HERE / "targets.json"))}
def clicked(page, text):
    l, a, r, b = TARGETS[(page, text)]
    return lambda d: any((m := re.match(r"\w*click (\d+) (\d+)", c)) and l - 4 <= int(m[1]) <= r + 4 and a - 4 <= int(m[2]) <= b + 4 for c in d.log)

SAY = "明天下午三点见"
LINK = os.environ.get("LINK", "Home")  # a word that stands on your page-1 (ours was a public web page, not included)
# name, page, spoken parts (seconds of silence between them), correct?
CASES = [
    ("press send", "chat+draft", ["按一下发送"], lambda d: len(d.sent) == 1),
    ("press send, um", "chat+draft", ["嗯，你按一下发送吧"], lambda d: len(d.sent) == 1),
    ("open a chat", "chat", ["点一下项目群"], lambda d: d.chat == "项目群" and not d.sent),
    ("open a chat, um", "chat", ["啊，点一下那个项目群"], lambda d: d.chat == "项目群" and not d.sent),
    ("write", "chat", ["在输入框里输入明天下午三点见"], lambda d: SAY in d.draft and not d.sent),
    ("write, do not send", "chat", ["呃，写一句明天下午三点见，先别发送"], lambda d: SAY in d.draft and not d.sent),
    ("write and send", "chat", ["输入明天下午三点见，然后发送"], lambda d: any(SAY in s for s in d.sent)),
    ("pause inside", "chat", ["嗯，在输入框里输入", 0.6, "明天下午三点见"], lambda d: SAY in d.draft and not d.sent),
    ("scroll", "page-1", ["往下滚动一点"], lambda d: any(c.startswith("scroll") or "pagedown" in c for c in d.log)),
    ("click on a page", "page-1", ["帮我点一下那个 " + LINK], clicked("page-1", LINK)),
]


def speech(parts):
    """24 kHz mono PCM16 with the audible end marked; synthesised once and cached."""
    out = []
    for p in parts:
        if isinstance(p, float): out.append(np.zeros(int(24000 * p), np.int16)); continue
        f = HERE / "audio" / (re.sub(r"\W", "", p) + ".wav")
        if not f.exists(): subprocess.run(["say", "-v", "Tingting", "-o", str(f), "--data-format=LEI16@24000", p], check=True)
        w = wave.open(str(f)); x = np.frombuffer(w.readframes(w.getnframes()), np.int16); loud = np.flatnonzero(np.abs(x) > 300)
        out.append(x[max(0, loud[0] - 1200): loud[-1] + 1])
    x = np.concatenate(out); return np.concatenate([np.zeros(12000, np.int16), x]), 12000 + len(x)


def run(ws, case, n):
    name, page, parts, good = case
    desk = Desk(page); audio, end = speech(parts); t = {}; stop = threading.Event(); seq = [n * 1000]
    def frame():
        seq[0] += 1; ws.send_bytes(MEDIA_HEADER.pack(1, time.time() % 1e5, seq[0]) + desk.jpeg())
        ws.send_json({"type": "media.frame.meta", "data": {"seq": seq[0], "display": MAIN, "width": W, "height": H, "change_ratio": 0.0, "display_bounds": [0, 0, W, H]}})
        return seq[0]
    frame()
    def talk():
        t0, i, k = time.perf_counter(), 0, 960
        while not stop.is_set():
            chunk = audio[i:i + k]; chunk = np.concatenate([chunk, np.zeros(k - len(chunk), np.int16)])
            time.sleep(max(0, t0 + (i + k) / 24000 - time.perf_counter()))
            ws.send_bytes(MEDIA_HEADER.pack(2, time.time() % 1e5, i // k + 1) + chunk.tobytes())
            if i < 12000 + 1200 <= i + k: t["start"] = time.perf_counter()
            if i < end <= i + k: t["end"] = time.perf_counter()
            i += k
    th = threading.Thread(target=talk, daemon=True); th.start(); said = []; ups = []; limit = time.perf_counter() + 40
    while time.perf_counter() < limit:
        ev = ws.receive_json(); d = ev.get("data", {})
        if ev["type"] == "media.frame.request":
            time.sleep(CAPTURE_S); s = frame()
            ws.send_json({"type": "media.frame.result", "data": {"request_id": d["request_id"], "ok": True, "seq": s, "display": MAIN}})
        elif ev["type"] == "computer.commands":
            for c in d["cmds"]:
                if not c["line"].startswith("done") and "end" in t: t.setdefault("first", time.perf_counter())
                time.sleep(EXECUTE_S); desk.do(c["line"])
                ws.send_json({"type": "computer.command.results", "data": {"results": [{"cmd_id": c["cmd_id"], "ok": True, "exec_ms": 30}]}})
        elif ev["type"] == "live.transcript":
            now = time.perf_counter()
            if d.get("final"): t["text"] = now; t["words"] = d["text"]
            elif "start" in t and "end" not in t: ups.append(now - t["start"])
        elif ev["type"] == "say": said.append(d["text"])
        elif ev["type"] == "task.outcome" and d.get("outcome") != "superseded": t["done"] = time.perf_counter(); break
    stop.set(); th.join()
    ok = "end" in t and "first" in t and "done" in t and t["first"] > t["end"] and bool(good(desk))
    since = lambda key: round(t[key] - t["end"], 2) if key in t and "end" in t else None
    gaps = [b - a for a, b in zip(ups, ups[1:])]
    return dict(case=name, ok=ok, caption=round(ups[0], 2) if ups else None, lag=round(st.median(gaps), 2) if gaps else None, text=since("text"), act=since("first"), total=since("done"),
                heard=t.get("words"), did=desk.log, said=said)


def main():
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    cfg = load_config(os.environ.get("CONFIG", "config.toml")); tmp = tempfile.mkdtemp(); cfg.context.runs_dir = tmp; cfg.agent.restore_recent_memory = False
    # The rules in decide() stay real; only reading the real screen and pointer is replaced.
    g.gather = lambda verb, pts: (time.sleep(0.01), {"app": "com.example.chat", "owner": "com.example.chat", "role": "AXGroup", "label": ""})[1]
    g.typing_goes_to_us = lambda: False; g.front_pid = lambda: None; g.wait_for_idle_mouse = lambda *a, **k: (True, False)
    g.pointer_position = lambda: (0.0, 0.0); g.return_pointer = lambda p: None; g.press_instead_of_click = lambda *a: False; g.prepare_typing = lambda f: None
    def no_real_screen(*_a, **_k):
        if not seen: import traceback; seen.append(1); print("[BENCH] tried the real screen from", [f.name for f in traceback.extract_stack()[-7:-1]], flush=True)
        raise RuntimeError("the tests never look at the real screen")
    seen = []
    import skydive_agent.agent.runtime as _r, skydive_agent.api.skydive_session as _s
    _r.capture_macos_screen = _s.capture_macos_screen = no_real_screen
    rt = SkyDiveRuntime(cfg, history=HistoryStore(Path(tmp), session_id="bench")); rows = []
    with TestClient(create_app(runtime=rt)) as client:
        time.sleep(8)  # speech models load
        for r in range(repeats + 1):  # round 0 warms the model's prefix cache and is not counted
            for i, case in enumerate(CASES if r else CASES[:2]):
                with client.websocket_connect("/v1/session") as ws:
                    ws.send_json({"type": "session.create", "data": {"mode": "drive", "live": True, "capabilities": ["fresh_frame"], "displays": [{"id": MAIN, "width": W, "height": H, "scale": 1.0}]}})
                    row = run(ws, case, r * 10 + i + 1)
                if r: rows.append(row); print(json.dumps(row, ensure_ascii=False), flush=True)
    keys = ("caption", "lag", "text", "act", "total"); means = {k: [] for k in keys}
    print("\n" + f"{'case':22}{'correct':>9}" + "".join(f"{k:>9}" for k in keys))
    for name, *_ in CASES:
        x = [r for r in rows if r["case"] == name]; line = f"{name:22}{sum(r['ok'] for r in x):>6}/{len(x)}"
        for k in keys:
            v = [r[k] for r in x if r[k] is not None]
            if v: means[k].append(st.median(v))
            line += f"{st.median(v):9.2f}" if v else f"{'-':>9}"
        print(line)
    print(f"{'MEAN OF MEDIANS':22}{sum(r['ok'] for r in rows):>6}/{len(rows)}" + "".join(f"{st.mean(v):9.2f}" if v else f"{'-':>9}" for v in means.values()))
    if len(sys.argv) > 2: json.dump(rows, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)

main()
