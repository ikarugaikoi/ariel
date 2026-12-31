"""The made-up Mac desktop (apps/desk.html) in an invisible, muted Chrome. Used by world.py."""
import atexit, base64, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
import websockets.sync.client as wsc
HERE = Path(__file__).resolve().parent
# While it runs, a new window of your own Chrome may open in here, unseen: close the bench first.
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))  # stopped from outside, it takes its browser along
KEYS = {"enter": ("Enter", 13), "escape": ("Escape", 27), "delete": ("Backspace", 8), "backspace": ("Backspace", 8), "forwarddelete": ("Delete", 46), "tab": ("Tab", 9), "space": (" ", 32), "up": ("ArrowUp", 38), "down": ("ArrowDown", 40),
        "left": ("ArrowLeft", 37), "right": ("ArrowRight", 39), "pageup": ("PageUp", 33), "pagedown": ("PageDown", 34), "home": ("Home", 36), "end": ("End", 35)}
EDIT = {"a": "selectAll", "z": "undo", "c": "copy", "v": "paste", "x": "cut"}


class Page:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="ariel-night-")
        self.proc = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.dir}", "--window-size=1920,1080", "--mute-audio", "--no-first-run",
                                      "--use-mock-keychain", "--password-store=basic", "--disable-background-networking", "--disable-sync", "--disable-extensions", "--hide-scrollbars", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(self.proc.kill)
        port = Path(self.dir) / "DevToolsActivePort"
        for _ in range(200):
            if port.exists() and port.read_text().count("\n"): break
            time.sleep(.05)
        import httpx
        base = f"http://127.0.0.1:{port.read_text().split()[0]}"
        target = next(t for t in httpx.get(base + "/json", trust_env=False).json() if t["type"] == "page")
        self.ws = wsc.connect(target["webSocketDebuggerUrl"], max_size=None, proxy=None); self.n = 0; self.lock = threading.RLock()
        self.call("Page.enable"); self.call("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)

    def call(self, method, **params):
        with self.lock:
            self.n += 1; me = self.n
            self.ws.send(json.dumps({"id": me, "method": method, "params": params}))
            while True:
                m = json.loads(self.ws.recv(timeout=20))
                if m.get("id") == me:
                    if "error" in m: raise RuntimeError(f"{method}: {m['error']}")
                    return m["result"]

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r: raise RuntimeError(str(r["exceptionDetails"].get("exception", {}).get("description", r))[:400])
        return r["result"].get("value")

    def load(self, setup=""):
        self.call("Page.navigate", url=(HERE / os.environ.get("DESK", "apps/desk.html")).as_uri())
        for _ in range(100):
            time.sleep(.03)
            try:
                if self.js("typeof S=='object' && document.readyState=='complete'"): break
            except RuntimeError: pass
        self.call("Page.bringToFront"); self.call("Emulation.setFocusEmulationEnabled", enabled=True)
        if setup: self.js(setup + ";draw()")

    def shot(self): return base64.b64decode(self.call("Page.captureScreenshot", format="jpeg", quality=82)["data"])

    def mouse(self, kind, x, y, button="left", clicks=1, mods=0, **more):
        self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button=button, clickCount=clicks, modifiers=mods, **more)

    def click(self, x, y, button="left", times=1):
        self.mouse("mouseMoved", x, y, "none", 0)
        for n in range(1, times + 1):
            self.mouse("mousePressed", x, y, button, n); self.mouse("mouseReleased", x, y, button, n)

    def key(self, keys):
        mods = sum({"alt": 1, "ctrl": 2, "cmd": 4, "shift": 8}.get(k, 0) for k in keys); main = next((k for k in keys if k not in ("alt", "ctrl", "cmd", "shift")), None)
        if main is None:
            for k in keys: name = {"alt": "Alt", "ctrl": "Control", "cmd": "Meta", "shift": "Shift"}[k]; self.call("Input.dispatchKeyEvent", type="rawKeyDown", key=name, code=name, modifiers=mods); self.call("Input.dispatchKeyEvent", type="keyUp", key=name, code=name)
            return
        if main not in KEYS and len(main) > 1 and not re.fullmatch(r"f\d{1,2}", main): raise ValueError(f"unknown_key: {main}")  # as the real one says
        name, code = KEYS.get(main, (main, ord(main.upper()) if len(main) == 1 else 0))
        more = {"commands": [EDIT[main]]} if mods & 4 and main in EDIT else {}
        text = {"text": "\r"} if main == "enter" and not mods & 4 else {"text": name} if len(name) == 1 and not mods & ~8 else {}
        self.call("Input.dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", key=name, code=name, windowsVirtualKeyCode=code, modifiers=mods, **text, **more)
        self.call("Input.dispatchKeyEvent", type="keyUp", key=name, code=name, windowsVirtualKeyCode=code, modifiers=mods)

    def type(self, text):
        # Claude's real box takes nothing typed over what is marked
        if self.js("(()=>{const a=document.activeElement;return !!(a&&a.isContentEditable&&String(getSelection()))})()"): return
        self.call("Input.insertText", text=text)

    def close(self):
        try: self.ws.close()
        except Exception: pass
        self.proc.terminate(); self.proc.wait(10); shutil.rmtree(self.dir, ignore_errors=True)

ALIASES = {"finder": "finder", "访达": "finder", "ファインダー": "finder", "safari": "safari", "浏览器": "safari", "mail": "mail", "メール": "mail", "邮件": "mail", "邮箱": "mail", "line": "line", "claude": "claude", "claude code": "claude", "notes": "notes", "メモ": "notes", "备忘录": "notes",
           "calendar": "calendar", "カレンダー": "calendar", "日历": "calendar", "reminders": "reminders", "リマインダー": "reminders", "提醒事项": "reminders", "music": "music", "ミュージック": "music", "音乐": "music", "system settings": "settings", "システム設定": "settings", "系统设置": "settings", "设置": "settings", "settings": "settings",
           "calculator": "calc", "計算機": "calc", "计算器": "calc", "numbers": "sheet", "表格": "sheet", "terminal": "term", "ターミナル": "term", "终端": "term"}
