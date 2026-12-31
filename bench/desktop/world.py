"""The fake Mac desktop (apps/desk.html) in an invisible Chrome, and Ariel's real program working in it.

Nothing of the real Mac is touched: mouse, keys, screen and what macOS says all come from the page.
"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
SRC = Path(os.environ.get("SRC", Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(SRC)); sys.dont_write_bytecode = True
os.environ.setdefault("SKYDIVE_FREE", "1")
from skydive_agent.actions import media, screens, executor as X
from skydive_agent.agent import runtime as RT
from skydive_agent.audio.asr import MockASR
from skydive_agent.config import load_config
NEW = (SRC / "skydive_agent/actions/guard.py").exists()
if NEW:
    from skydive_agent.actions import fields, guard as g, hands as H, mac, scope
    from skydive_agent.actions.executor import Executor as MacOSExecutor
    from skydive_agent.agent.history import HistoryStore
    from skydive_agent.llm.client import LLM
    PARTS = (g, mac, fields)
else:
    from skydive_agent.actions import local_guard as g
    from skydive_agent.actions.executor import MacOSExecutor
    from skydive_agent.agent.runtime import SkyDiveRuntime
    from skydive_agent.context.history_store import HistoryStore
    mac, PARTS = g, (g,)
from skydive_agent.types import ActionResult, ScreenFrame

from page import ALIASES, CHROME, HERE, Page
import give_way; give_way.on()  # the user's Ariel comes first


class Focus:
    """The field that has the keyboard, as macOS would describe it."""
    def __init__(self, page): self.page = page
    def __eq__(self, other): return isinstance(other, Focus)
    __hash__ = object.__hash__


class Spot:
    """A control, by its place."""
    def __init__(self, x, y): self.at = x, y


PAGE: Page = None


def attr(el, name):
    if name == "AXFocusedUIElement": return Focus(PAGE) if PAGE.js("focus_()") else None
    if isinstance(el, Spot): return (PAGE.js(f"facts({el.at[0]},{el.at[1]})") or {}).get("on") if name == "AXValue" else None
    if not isinstance(el, Focus): return None
    f = PAGE.js("focus_()") or {}
    return {"AXRole": f.get("role"), "AXValue": f.get("value"), "AXSelectedText": f.get("sel") or "", "AXTitle": f.get("field")}.get(name)


def gather(verb, points):
    f, front = {}, PAGE.js("front_()"); f["app"], f["place"] = front["bundle"], f"{front['title']} {front['app']}"
    if verb in ("type", "press", "hotkey"):
        now = PAGE.js("focus_()"); f["focus"] = Focus(PAGE) if now else None
        if now: f.update(focus_role=now["role"], draft=now["value"], value=now["value"], selection=now["sel"], field=now["field"], secure=now["secure"])
    for x, y in points[:1]:
        here = PAGE.js(f"facts({x},{y})") or {}
        f.update(label=here.get("label", ""), role=here.get("role"), inherited=here.get("inherited"), owner=here.get("app"), line=here.get("line") or "", element=Spot(x, y))
    f.setdefault("label", ""); return f


def read_view():
    front, now = PAGE.js("front_()"), PAGE.js("focus_()")
    return mac.Snapshot(windows=((4242, 1, (0., 0., 1920., 1080.)),), front=4242, title=front["title"], field=Focus(PAGE) if now else None, draft=None if not now or now["secure"] else now["value"])


def select(el, start, length):
    if os.environ.get("NO_SELECT"): return True  # an app in which macOS cannot put the caret
    PAGE.js(f"caret_(document.activeElement,{start},{length})"); return True


def span(el):
    now = PAGE.js("focus_()"); return tuple(now["span"]) if now and now.get("span") else None


for k, v in {"running_apps": lambda: PAGE.js("[...new Set([...S.open,'finder','line','mail','claude','music'])].map(a=>APPS[a][0])"), "gather": gather, "_attr": attr, "read_view": read_view, "_select": select, "_span": span, "in_field": lambda here, point: PAGE.js(f"infield_({point[0]},{point[1]})"), "typing_goes_to_us": lambda: False, "front_pid": lambda: 4242, "_bundle": lambda pid: PAGE.js("front_().bundle"), "app_name": lambda pid: PAGE.js("front_().app"),
             "wait_for_idle_mouse": lambda *a, **k: (True, False), "pointer_position": lambda: (0, 0), "return_pointer": lambda p: None, "press_instead_of_click": lambda *a: False, "user_acted_at": lambda: 0.0, "_mouse_busy": lambda *a: False, "turning": lambda *a: False,
             "place": lambda *a: f"{PAGE.js('front_()')['title']} {PAGE.js('front_()')['app']}", "typing_nowhere": lambda: False, "top_at": lambda x, y: PAGE.js(f"facts({x},{y})"), "span_of": span, "attr": attr, "bundle": lambda pid: PAGE.js("front_().bundle"), "mouse_busy": lambda *a: False,
             "_top_at": lambda x, y: PAGE.js(f"facts({x},{y})"), "typing_here": lambda p: Focus(PAGE) if PAGE.js("focus_()") else None, "snapshot": lambda *a, **k: read_view(), "box_facts": lambda *a: None}.items():
    if not NEW: setattr(g, k, v)
    for part in PARTS if NEW else ():
        if hasattr(part, k): setattr(part, k, v)
def _never(*a): raise RuntimeError("a test must not touch the real Mac")


if (SRC / "skydive_agent/actions/commands.py").exists():  # COMMANDS="开灯;备份照片": the user has these, and nothing of them is run
    from skydive_agent.actions import commands
    commands.known = lambda: [commands.Command(x, "true") for x in os.environ.get("COMMANDS", "").split(";") if x]
    commands.run = _never


if NEW:
    H.rest = lambda *a: (True, False)
    mac.let_go, mac.tap_modifier = lambda: None, lambda keys: PAGE.key(list(keys))


    def click_with(point, key):
        (x, y), m = point, {"cmd": 4, "shift": 8}[key]
        PAGE.mouse("mouseMoved", x, y, "none", 0, m); PAGE.mouse("mousePressed", x, y, "left", 1, m); PAGE.mouse("mouseReleased", x, y, "left", 1, m)
    mac.click_with = click_with
if not NEW: X.check_macos_permissions = lambda: {"quartz_available": True, "accessibility": True}
X.get_macos_logical_bounds = lambda *a, **k: (0.0, 0.0, 1920.0, 1080.0)
import Quartz as _Q  # noqa: E402
_Q.CGEventPost = _never
_Q.CGDisplayBounds = lambda d: _Q.CGRectMake(0, 0, 1920, 1080)  # else display 1 is one point wide, and macOS "sees" the same corner everywhere
screens.displays = lambda: {1: (0, 0, 1920, 1080)}; screens.current = 1; screens.front_window = lambda: None


def now_playing():
    if PAGE.js("!!S.unknownvideo"): return media.Media("com.apple.Music", PAGE.js("S.music.ls[S.music.i][0]"), PAGE.js("S.music.playing"))
    v = PAGE.js("(()=>{const v=S.safari.video,m=S.music,b=S.safari.tabs.some(t=>t.u=='bili');return m.playing?['com.apple.Music',m.ls[m.i][0],true]:b?['com.apple.Safari',EP[v.ep-1][0],v.playing]:S.open.includes('music')?['com.apple.Music',m.ls[m.i][0],m.playing]:null})()")
    return media.Media(*v) if v else None


def set_playing(on):
    now = now_playing()
    if now and now.playing != on: PAGE.js(f"(S.music.touched=true,0)");  PAGE.js(f"(S.music.playing=false,S.safari.video.playing={str(on).lower()},S.safari.video.changes++,draw())" if now.app.endswith("Safari") else f"(S.music.playing={str(on).lower()},draw())")
    return now_playing()


def volume(to=None, by=None, mute=None):
    was = PAGE.js("S.settings.vol"); now = max(0, min(100, round(to if to is not None else was + by if by is not None else was)))
    PAGE.js(f"(S.settings.vol={now},S.settings.muted={str(bool(mute)).lower()},draw())"); return was, now, bool(mute)


media.look, media.set_playing, media.volume = now_playing, set_playing, volume
media.in_view = lambda m: PAGE.js("front_().bundle") == m.app



class Hands(MacOSExecutor):
    async def send(self, verb, args, frame, facts): await asyncio.to_thread(self._exec_quartz_sync, verb, args)

    async def open_app(self, name):
        try: await self._open_app(name)
        except RuntimeError as exc: return str(exc)

    async def open_url(self, url): await self._open_url(url)

    async def _open_app(self, raw):
        app = ALIASES.get(raw.strip().lower().removesuffix(".app"))
        if not app: raise RuntimeError(f"Failed to open app {raw!r}: not found")
        await asyncio.to_thread(PAGE.js, f"open_('{app}')")

    async def _open_url(self, url):
        await asyncio.to_thread(PAGE.js, f"(open_('safari'),$('#ad').value={json.dumps(url)},addr())")

    def _exec_quartz_sync(self, verb, args, frame=None):
        p = PAGE; at = lambda a, b: (args[a] * 1.92, args[b] * 1.08)  # noqa: E731
        if verb == "click" and args.get("with"):
            x, y = at("x", "y"); m = {"cmd": 4, "shift": 8}[args["with"]]; p.mouse("mouseMoved", x, y, "none", 0, m); p.mouse("mousePressed", x, y, "left", 1, m); p.mouse("mouseReleased", x, y, "left", 1, m)
        elif verb == "click": p.click(*at("x", "y"), {"right": "right"}.get(args.get("button"), "left"))
        elif verb == "right_click": p.click(*at("x", "y"), "right")
        elif verb == "double_click": p.click(*at("x", "y"), times=2)
        elif verb == "drag":
            (x1, y1), (x2, y2) = at("x1", "y1"), at("x2", "y2"); p.mouse("mouseMoved", x1, y1, "none", 0); p.mouse("mousePressed", x1, y1)
            for n in range(1, 9): p.mouse("mouseMoved", x1 + (x2 - x1) * n / 8, y1 + (y2 - y1) * n / 8, "left", 0, buttons=1)
            p.mouse("mouseReleased", x2, y2)
        elif verb == "scroll": p.mouse("mouseWheel", *at("x", "y"), "none", 0, deltaX=args.get("dx", 0), deltaY=args.get("dy", 0))
        elif verb == "type" and args.get("loose") and not PAGE.js("focus_()"): p.call("Input.dispatchKeyEvent", type="keyDown", key=args["text"], text=args["text"]); p.call("Input.dispatchKeyEvent", type="keyUp", key=args["text"])
        elif verb == "type": p.type(str(args.get("text", "")))
        elif verb in ("press", "hotkey"): p.key([str(k).lower() for k in args["keys"]])
        time.sleep(.03)


def installed(goal):
    m = re.match(r"^(?:嗯|呃|啊|那个|帮我|请|[,，\s])*(?:打开|切换到|切到|切回)(?:一下)?\s*(.+?)[\s。.!！吧]*$", goal.strip())
    return {"finder": "Finder", "safari": "Safari", "claude": "Claude"}.get(ALIASES.get(m[1].lower()) if m else None) or (m and ALIASES.get(m[1].lower()) and m[1]) or None


RT.match_open_app = installed

from skydive_agent.agent import free as FR  # noqa: E402
_look = FR.Brain.locate


async def _noted(self, image, what, x, y):
    return await _look(self, image, what, x, y)


FR.Brain.locate = _noted


_exec = asyncio.create_subprocess_exec


async def _no_real_mac(*words, **k):
    """Nothing of this may reach the real Mac: no volume, no player, no app."""
    raise PermissionError(f"not on the real Mac: {words[0]}")


asyncio.create_subprocess_exec = _no_real_mac


def start(page):
    global PAGE; PAGE = page




class Session:
    """One conversation with Ariel in a fresh desktop."""

    def __init__(self, page, setup=""):
        start(page); page.load(setup); self.page, self.say = page, []
        cfg = load_config(str(SRC.parent / "config.toml")); self.tmp = tempfile.mkdtemp(prefix="ariel-run-")
        cfg.context.runs_dir, cfg.agent.free, cfg.agent.watch_max_edge = self.tmp, True, 1920
        cfg.llm.dialect, cfg.llm.base_url, cfg.llm.model = "qwen4", *(os.environ.get("BRAIN") or "http://127.0.0.1:8000/v1 Qwen4-35B-A3B-GSQ-RCO-IQ3_S").split()  # never anything that costs money; BRAIN="http://127.0.0.1:8041/v1 venus" = another model here
        scope.start() if NEW else g.start_session()
        me = self

        class Told(Hands):
            async def execute(self, cmd, frame):
                if cmd.verb == "say": me.say.append(str(cmd.args.get("text", "")))
                return await super().execute(cmd, frame)
        if NEW:
            self.rt = RT.Runtime(cfg, llm=LLM(cfg.llm), executor=Told(), history=HistoryStore(self.tmp, "t")); self.rt.eyes.fresh = lambda: self._look(0)
        else:
            self.rt = SkyDiveRuntime(cfg, asr=MockASR(""), executor=Told(coord_space="normalized"), history=HistoryStore(self.tmp, session_id="t"))
            self.rt._resolved_target = lambda: "macos"
            self.rt._fresh_frame_provider = lambda seq: self._look(seq)

    async def _look(self, seq):
        jpg = await asyncio.to_thread(self.page.shot)
        if (edge := int(os.environ.get("EDGE", 1920))) != 1920:
            import io; from PIL import Image
            out = io.BytesIO(); Image.open(io.BytesIO(jpg)).resize((edge, edge * 9 // 16), Image.LANCZOS).save(out, "JPEG", quality=85); jpg = out.getvalue()
        return ScreenFrame(jpeg_bytes=jpg, width=edge, height=edge * 9 // 16, seq=seq, ts=time.time(), display_id=1)

    async def first_look(self):
        first = await self._look(0)
        self.rt.eyes.keep(first, "screen") if NEW else self.rt.update_frame(first.jpeg_bytes, first.width, first.height)

    async def tell(self, said, limit=float(os.environ.get("LIMIT", 90))):
        n = len(self.say); t = time.monotonic()
        await self.first_look()
        try: out = await asyncio.wait_for(self.rt.submit_text(said, source="voice", wait=True), limit)
        except asyncio.TimeoutError:
            await self.rt.stop_current(reason="user_stop"); out = {"status": "timeout", "total_steps": 0}
        return {"said": said, "status": out.get("status"), "steps": out.get("total_steps"), "s": round(time.monotonic() - t, 1), "say": self.say[n:]}

    def state(self): return self.page.js("S")

    async def close(self):
        await self.rt.llm.aclose(); shutil.rmtree(self.tmp, ignore_errors=True)


# ---------------------------------------------------------------- as if it had been spoken: TIMED=1
if os.environ.get("TIMED"):
    import zlib
    from skydive_agent.endpoint import wait_ms
    _name = "do" if NEW else "_do"; _do, _execute = getattr(FR.FreeAgent, _name), Hands.execute
    MARK = {}

    async def _do_marked(self, step, name, a, seen):
        MARK.setdefault("do", time.monotonic()); return await _do(self, step, name, a, seen)

    async def _execute_marked(self, cmd, frame):
        if cmd.verb not in ("say", "done"): MARK.setdefault("act", time.monotonic())
        return await _execute(self, cmd, frame)
    setattr(FR.FreeAgent, _name, _do_marked); Hands.execute = _execute_marked

    async def tell(self, said, limit=float(os.environ.get("LIMIT", 90))):
        """The times are those of the real log: a draft 0.25 s after the last word, the checked words 0.36 s after it, and then the wait
        whether more is coming. One draft in six is not what was said."""
        n, rt = len(self.say), self.rt; MARK.clear()
        ready = getattr(rt, "get_ready", None) or (lambda words="": None)
        await self.first_look()
        ready(""); await asyncio.sleep(min(1.2, max(.8, len(said) * .19)))  # speaking
        end = time.monotonic(); at = lambda s: asyncio.sleep(max(0, end + s - time.monotonic()))  # noqa: E731
        draft = said[:-2] if zlib.crc32(said.encode()) % 6 == 0 and len(said) > 5 else said
        await at(.25); ready(draft)
        await at(.36); ready(said)
        hold = wait_ms(said, silence_ms=320) / 1000
        await at(.355 + hold)
        begun = time.monotonic()
        try: out = await asyncio.wait_for(rt.submit_text(said, source="voice", wait=True), limit)
        except asyncio.TimeoutError:
            await rt.stop_current(reason="user_stop"); out = {"status": "timeout", "total_steps": 0}
        done = time.monotonic()
        return {"said": said, "status": out.get("status"), "steps": out.get("total_steps"), "s": round(done - end, 2), "say": self.say[n:], "hold": round(hold, 2), "same": draft == said,
                "act": round(MARK["act"] - end, 2) if "act" in MARK else None, "do": round(MARK["do"] - end, 2) if "do" in MARK else None, "wait": round(begun - end, 2)}
    Session.tell = tell
