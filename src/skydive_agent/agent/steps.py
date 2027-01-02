"""One step the model has asked for: found on the screen, done, and what came of it, in words for the model.

Every step reports what macOS says about it. The picture shows neither the name of a button nor a thin line in a box.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import TYPE_CHECKING, Any

from ..actions import commands, fields, guard, hands, mac, media, screens
from ..types import ActionCommand, ActionResult
from .ahead import Thought, place, result as came_of
from .brain import Turn
from .frames import SMALLEST, changed_part, later, same_spot

if TYPE_CHECKING:
    from .runtime import Runtime

_KEYS = {"arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right", "return": "enter", "esc": "escape", "del": "delete", "command": "cmd", "control": "ctrl", "option": "alt", "page_up": "pageup", "page_down": "pagedown", "spacebar": "space"}
TO_BE_SENT = "还差一步：用户这句话里已经说了要发，现在按 enter 发出去。"
CLOSELY_S = 0.6    # so long after the beginning what has changed is looked at closely, and then ever more seldom
ANYWHERE_S = 10.0  # and when nothing has changed in that window for so long, whatever has changed is looked at closely
ELSEWHERE_S = 3.0  # what changes outside the window that is watched is looked at no oftener
HEARS_S = 0.3  # macOS says in 0.05 s what plays; a click waits no longer for it
NOT_YET = float("inf")  # a question the user has not heard yet: nothing said before that is a yes to it (free.delivered)
OFF = "“允许控制桌面”的开关现在关着，什么都动不了。告诉用户：要我动手，先在设置的“通用”里把它打开。"


class Failed(str):
    """What is told of a step that was not done. Nothing that was to follow it in the same breath is done then."""
    detail = ""  # for the user alone


class Gone(Failed):
    """The button disappeared before the click. Keep watching."""


class Again(Failed):
    """Held back once, and it says so: called again it is done. So this was no try that came to nothing (free.Repeats)."""


Did = tuple[str, bool]  # (what came of it, whether the screen may look different now)


def _combo(text: str) -> list[str]:
    """ "cmd+shift+t" -> its keys. A plus sign alone, or at the end ("cmd++"), is the key itself."""
    text = text.strip().lower()
    last = ["+"] if text == "+" or text.endswith("++") else []
    return [_KEYS.get(k, k) for k in re.split(r"\s*\+\s*", text.rstrip("+") if last else text) if k] + last


def one_after_another(keys: str) -> list[str]:
    """ "3 8 * 2 7 enter" is six keys, "cmd + a" is one."""
    text = re.sub(r"(?<=[a-zA-Z])\s*\+\s*(?=[a-zA-Z])", "+", keys.strip())
    return text.split() or [""]


def _written_otherwise(text: str, said: str) -> tuple[str, str] | None:
    """(組会, 组会): the user's word in the characters of the window it goes to."""
    try:
        from Foundation import NSString
        plain = str(NSString.stringWithString_(text).stringByApplyingTransform_reverse_("Hant-Hans", False) or "")
    except Exception:
        return None
    if len(plain) != len(text):
        return None
    for n, (a, b) in enumerate(zip(text, plain)):
        if a != b and a not in said:
            for m in (n - 1, n):
                if m >= 0 and len(plain[m:m + 2]) == 2 and plain[m:m + 2] in said:
                    return text[m:m + 2], plain[m:m + 2]
    return None


def same_step(c: dict[str, Any]) -> str:
    """The same step again? A place a few pixels away with another name for it is no other step."""
    a = c["args"]
    try:
        if c["name"] in ("click", "drag"):
            return " ".join([c["name"], str(a.get("button") or ""), str(bool(a.get("double"))), str(a.get("with") or ""), *(str(round(float(a[k]) / 12)) for k in ("x", "y", "x1", "y1", "x2", "y2") if k in a)])
    except (TypeError, ValueError):
        pass
    return f"{c['name']} {json.dumps(a, ensure_ascii=False, sort_keys=True)}"


def same_deed(c: dict[str, Any]) -> str:
    """The same thing tried again, wherever it was aimed at: these words typed with a place named or without."""
    return f"type {c['args'].get('text')}" if c["name"] == "type" and c["args"].get("text") else same_step(c)


def _in_the_field() -> tuple[Any, str | None]:
    """The field with the keyboard, and what stands in it."""
    try:
        view = mac.read_view()
        return view.field, view.draft
    except Exception:
        return None, None


class Steps:
    """The hands of a conversation (free.py). What it keeps in mind of the request that is going on stands here."""

    def __init__(self, rt: "Runtime", brain: Any):
        self.rt, self.brain = rt, brain
        self.said, self.warned = "", set()  # the request, and what it was warned of already
        self.clicked: tuple[str, str] | None = None  # the last click of this request: where, and what macOS called it
        self.counted: str | None = None               # the last click, if it was one of several at once ("点三下")
        self.played: media.Heard | None = None  # what was on when the model last heard of it; it cannot see it
        self.its_own: tuple[str, str] | None = None  # the window whose video that is, although macOS has no title for it
        self.deaf = False    # macOS took too long to say it: not asked again in this request
        self.in_a_row = False  # this step is not the first of its answer: meant, whatever has come of the one before
        self.clicked_at, self.still = 0.0, False      # when; and whether the screen has looked the same since
        self.before: list[tuple[Any, str, str, int]] = []  # (field, what stood in it before a change of Ariel's, what after, in which request)
        self.asked_for = 0   # which request this is
        self.taken = False   # the user has the mouse or the keyboard: nothing more is done
        self.unsent = False  # something was not sent, because nobody knows whether the user said it: nothing more is done
        self.pictured = 0.0  # when the screen was as the model has seen it last
        self.asked: tuple[guard.Held, float, ActionCommand | commands.Command] | None = None  # the step that waits for a yes: what it is, since when, and the very command
        self.order: asyncio.Task[bool] | None = None  # whether the user has told it to send: asked together with the first question
        self.ran: dict[str, int] = {}  # command -> reply in which it succeeded
        self.running: dict[str, asyncio.Task[tuple[int, str]]] = {}  # the user's commands that are not over yet
        self.watching: set[asyncio.Task[None]] = set()  # who tells the user when one of them is
        self.cut_off: dict[str, float] = {}  # one that was running when the user spoke on, and since when
        self.news: list[str] = []  # what has become of things since the model was last asked: told with the next request
        self.aimed: Thought | None = None  # a thought ahead that has looked for the place of the first click, too

    def begin(self, said: str) -> None:
        self.ran = {}
        self.said, self.warned, self.clicked, self.counted = said, set(), None, None
        self.played, self.its_own, self.deaf, self.in_a_row = None, None, False, False
        self.asked, self.taken, self.unsent, self.pictured = None, False, False, time.time()
        self.asked_for += 1
        guard.begin(said)
        hands.begin()

    async def do(self, step: int, name: str, a: dict[str, Any], seen: Turn) -> Did:
        """`seen`: the turn with the picture that the model has gone by."""
        if self.rt.executor.off:
            return Failed(OFF), False
        if name in ("volume", "play_video"):
            if not await self.rt.cleared() or self.rt.cancelled.is_set():
                return Failed("用户打断了，没有做。"), False
            self.rt.voice_begun()  # else a hum right after it has the whole sentence done again: five louder, and five louder
        try:
            other = {"wait": self._wait, "look_at_screen": self._look_at, "volume": self._volume, "play_video": self._play, "type": self._type, "caret": self._write, "run_command": self._users_own}.get(name)
            return await (other(step, a, seen) if other else self._act(step, name, a, seen))
        except (KeyError, TypeError, ValueError) as exc:
            return Failed(f"这一步没法执行：参数不对（{type(exc).__name__} {exc}）。"), False

    # ---------------------------------------------------------------- what macOS does itself
    async def _wait(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        if str(a.get("until") or "").strip():
            return await self._watch(step, a, seen)
        await asyncio.sleep(max(0.2, min(10.0, float(a.get("seconds") or 1))))
        return "等过了。", True

    async def _look_at(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        way = str(a.get("which") or "")
        target = await asyncio.to_thread(screens.named, way)
        if not target or self.rt.look_at is None or not await self.rt.look_at(target):
            return Failed("那边没有屏幕，或者没切过去。"), False
        self.rt.history.log_actions(step, f"look_at_screen {way}", [])
        return f"你现在看的是{way}那块屏幕，用户眼前什么都没变。" + (f"另外，{rest}。" if (rest := await asyncio.to_thread(screens.others)) else ""), True

    async def _volume(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        if guard.fence:
            return Failed("现在是测试，不能动音量。"), False
        number = lambda k: float(a[k]) if isinstance(a.get(k), (int, float)) and not isinstance(a.get(k), bool) else None  # noqa: E731
        was = await asyncio.to_thread(media.volume, number("to"), number("by"), a.get("mute") if isinstance(a.get("mute"), bool) else None)
        self.rt.history.log_actions(step, f"volume {json.dumps(a)}", [])
        if was is None:
            return Failed("macOS 调不了现在这个输出设备的音量。"), False
        return f"macOS 说：音量原来 {was[0]}，现在 {was[1]}{'，静音' if was[2] else ''}。", True

    async def _play(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        if guard.fence:  # a test must never touch what the user listens to
            return Failed("现在是测试，不能动 macOS 的播放。"), False
        want, now = {"true": True, "false": False}.get(str(a.get("playing")).lower()), await asyncio.to_thread(media.heard)
        before, (news, here) = now.media, await self._plays(now)
        if want is None:  # to find out whether it plays, it stopped the video
            return ("macOS 说现在没有它管得到的视频或音乐，看截图。" if before is None else media.says(before) + (await self._where(now)).lstrip("，")), False
        if here and before.playing == want:  # a click in the same breath
            return f"没有再做：{news}", True
        if want and before is not None and not before.playing and (aside := await self._where(now)):
            # "把视频放一下" in front of a page macOS knows nothing of started the song that was paused in Music.
            if "song" not in self.warned:
                self.warned.add("song")
                if not before.title:
                    return Again(f"还没有放：macOS 手上有一个暂停着的{aside}。用户要的就是它（刚才在放的那个，或者和眼前页面上的进度、全长对得上），就再调用一次；要的是眼前页面上另一个，才点页面上的播放键。"), False
                return Again(f"还没有放：macOS 手上暂停着的是“{before.title[:60]}”{aside}。用户要的是眼前页面上的视频，就点页面上的播放键；他要的就是“{before.title[:30]}”，才再调用一次。"), False
            if not before.title:  # the model has compared them, and has not tried the page since
                self.its_own = now.window
        after = await asyncio.to_thread(media.set_playing, want) if before and before.playing != want else before
        now = media.Heard(after, now.window)
        self.played = now if after is not None else self.played
        self.rt.history.log_actions(step, f"play_video {want}", [])
        if after is None:
            return "macOS 说现在没有它管得到的视频或音乐。要放的话，点页面上的播放键。", False
        return (f"macOS 说：{'正在播放' if after.playing else '已经暂停'}" + ("" if before.playing != want else "（本来就是）") + (f"，“{after.title[:60]}”" if after.title else "") + await self._where(now)
                + ("" if after.playing == want else "。没有听话，试试点页面上的键")), True

    async def _users_own(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        """One of the commands the user has written down."""
        if (one := commands.named(str(a.get("which") or ""))) is None:
            return Failed("用户的命令表里没有这一条，什么都没有执行。"), False
        if guard.voice_doubted():
            return Failed("没有执行：没听准是不是用户在说话。请他再说一遍，说长一点。"), False
        if self.ran.get(one.does, step) < step:
            return f"“{one.does}”刚才已经执行了，没有再来一次。", False
        if one.asks:
            self.asked = guard.Held("command", one.does, f"要执行“{one.does}”吗？"), NOT_YET, one
            return Failed("拦下了，没有做，先问用户。"), False
        return await self.execute(step, one)

    async def execute(self, step: int, one: commands.Command, *, direct: bool = False) -> Did:
        """Also when the user has just said yes, or has said it as it stands in the list."""
        if guard.fence:
            return Failed("现在是测试，不能执行命令。"), False
        if one.does in self.running or time.monotonic() - self.cut_off.get(one.does, float("-inf")) < 10:
            return f"“{one.does}”刚才已经执行了，没有再来一次。", False
        if not await self.rt.cleared() or self.rt.cancelled.is_set():
            return Failed("用户打断了，没有做。"), False
        self.rt.voice_begun()  # else a hum right after it has the whole sentence done again
        self.rt.history.log_actions(step, f"run_command {one.does}", [])
        ran = self.ran  # it may finish during a different request

        async def run_command() -> tuple[int, str]:
            code, wrote = await commands.run(one)
            if code == 0:
                ran[one.does] = step
            return code, wrote
        run = self.running[one.does] = asyncio.create_task(run_command())
        self.rt.dispatched_at = time.time()
        try:
            await asyncio.wait([run], timeout=commands.AT_ONCE_S)
        except asyncio.CancelledError:  # the user goes on speaking: it runs all the same, once, and whoever answers has to know
            self.cut_off[one.does] = time.monotonic()
            self.news.append(f"（“{one.does}”刚才已经执行了，别再执行。）")
            self._watch_over(one, run, direct)
            raise
        if not run.done():
            self._watch_over(one, run, direct)
            return "已经执行了，要一会儿才跑完。跑完了程序会自己告诉用户，不用等，也别再执行。现在只告诉他在做了。", False
        del self.running[one.does]
        code, wrote = run.result()
        wrote = f"它输出的是：{wrote}" if wrote else ""
        if code == 0:
            return f"执行完了，成功。{wrote}", True
        failed = Failed(f"执行了，但没有成功（代码 {code}）。" + ("" if direct else wrote))
        if direct:
            failed.detail = wrote
        return failed, True

    def _watch_over(self, one: commands.Command, run: "asyncio.Task[tuple[int, str]]", direct: bool) -> None:
        """It takes its time: the user is told when it is over, but not in the middle of a sentence or of something else, and not
        while a question is open: a "好的" would be a yes to that. What it wrote is for the model that ran it, for "多少？", and no other."""
        model = None if direct else self.brain.model

        async def watch() -> None:
            code, wrote = await asyncio.shield(run)
            del self.running[one.does]
            print(f"[COMMANDS] {one.does}: {code}", flush=True)
            while not self.rt.is_idle or not self.rt.may_go_on.is_set() or self.rt.still_speaking() or self.open_question() is not None or self.offers_to_send():
                await asyncio.sleep(0.3)
            more = f"它输出的是：{wrote}" if wrote and self.brain.model == model else ""
            self.news.append(f"（刚才执行的“{one.does}”跑完了，{'成功' if code == 0 else f'没有成功，代码 {code}'}。{more}已经告诉用户了。）")
            await self.rt.executor.say(f"好了：{one.does}。" if code == 0 else f"没有成功：{one.does}。{wrote.split(' / ')[-1][:80]}", False)
        task = asyncio.create_task(watch())
        self.watching.add(task)
        task.add_done_callback(self.watching.discard)

    async def _where(self, now: media.Heard) -> str:
        return "" if not now.media.title and now.window is not None and now.window == self.its_own else await asyncio.to_thread(media.where, now.media)

    async def _hear(self) -> media.Heard | None:
        """What is on now; None: macOS does not say it in time."""
        if self.deaf:
            return None
        try:
            return await asyncio.wait_for(asyncio.to_thread(media.heard), HEARS_S)
        except TimeoutError:
            self.deaf = True
            return None

    async def _plays(self, now: media.Heard | None) -> tuple[str, bool]:
        """What is new since the model last heard of it, and whether that is before the user's eyes. The picture shows it late: on
        once the first click started a video, the button still looked paused, and the second click stopped it again."""
        was = self.played
        if now is None or now.media is None and was is not None:  # no answer: what was known stays
            return "", False
        self.played = now
        if was is None:
            return "", False
        news, here = await asyncio.to_thread(media.news, was.media, now.media, now.window[0] if now.window else "")
        if here and not now.media.title and (now.media.playing or now.window == was.window):  # what stops may be what was left behind in another tab
            self.its_own = now.window
        return news, here

    async def _watch(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        """Keeps its eyes on the screen until it looks as the model said, and clicks at once if it was told where.

        Waiting a guessed number of seconds and then looking took 3 to 5 s to notice that something had changed. The app
        sends every change of the screen; each one is shown to the model, which says whether this is it. That is a quick look without
        thinking, and the words may have been guessed ("写着 Go", and there stood "Click!"): so what has changed is also looked at
        closely, beside it, and the eyes never leave the screen. Only the window that it is about counts; the rest is seen every 3 s.
        """
        rt, eyes, until, began = self.rt, self.rt.eyes, str(a["until"]).strip(), time.monotonic()
        spot = self._at(a["x"], a["y"], seen.size) if a.get("x") is not None and a.get("y") is not None else None
        # What it had before its eyes when it decided to wait: it may have changed while it was still thinking. After a click in the
        # same breath that is the page from before the click, and what the click itself has changed is not what it waits for.
        base = None if self.in_a_row else seen.image
        end, last, looks, asked_at = began + max(1.0, min(120.0, float(a.get("seconds") or 30))), None, 0, 0.0
        close, closely, gap, close_at, moved_at = None, None, CLOSELY_S, began + CLOSELY_S, began  # the task, the picture it is about, when the next may begin; the last change there
        frame, pulled, recheck = eyes.latest, began, False
        hearing = asyncio.create_task(self._hear()) if spot and self.played is None and not guard.fence else None  # now, not when it has to click
        if frame is not None and rt.dispatched_at and frame.ts <= rt.dispatched_at:  # something was clicked in the same breath: the screen from before it says nothing
            frame = await eyes.pull(0.5)
        try:
            while time.monotonic() < end and not rt.cancelled.is_set():
                if hands.taken() or hands.pressed_since(self.pictured) and not await asyncio.to_thread(hands.free):
                    self.taken = True
                    return Failed("用户自己在用鼠标或键盘，没有再等。"), False
                there, how = False, ""
                if frame is not None and frame is not last:
                    aside = None if guard.fence else await asyncio.to_thread(screens.aside, spot, frame)
                    restless = await asyncio.to_thread(eyes.moving, frame.ts, frame.display_id)  # a caret that blinks, a small wheel that turns
                    quiet = restless if aside is None else aside if restless is None else aside | restless
                    moved = last is None or await asyncio.to_thread(changed_part, last.jpeg_bytes, frame.jpeg_bytes, aside) > 0
                    if last is None or moved and await asyncio.to_thread(changed_part, last.jpeg_bytes, frame.jpeg_bytes, quiet) > 0:
                        moved_at = time.monotonic()
                    elif time.monotonic() - asked_at < 1:  # nothing but that: a number that runs may be what it waits for, but once a second is enough
                        moved = False
                    if moved or time.monotonic() - asked_at >= ELSEWHERE_S and await asyncio.to_thread(changed_part, last.jpeg_bytes, frame.jpeg_bytes) > 0:
                        last, looks, asked_at = frame, looks + 1, time.monotonic()
                        there = await self._is_it(frame, until, base)
                        base = base or frame.jpeg_bytes
                confirmed, recheck = recheck and there, False
                seen_at = last
                if close is not None and close.done():
                    if close.result() and not there:
                        there, how, seen_at = True, " closely", closely
                        if spot and last is closely and eyes.fresh is not None:
                            frame = await eyes.pull(0.5) or frame
                    close = None
                if there and time.monotonic() < end:
                    if spot:
                        if hearing is not None and hearing.done():
                            await self._plays(hearing.result())
                            hearing = None
                        frame = frame if frame and later(frame, last) else last
                        if later(frame, eyes.latest):
                            eyes.latest = frame
                        self.pictured = max(self.pictured, frame.ts)
                    print(f"[free watch] {until[:40]!r} seen{how} after {time.monotonic() - began:.2f}s, {looks} looks, last {time.monotonic() - asked_at:.2f}s", flush=True)
                    waited = f"等到了（等了 {time.monotonic() - began:.1f} 秒）。"
                    if spot is None:
                        return waited, True
                    said, moved = await self._act(step, "click", {"x": a["x"], "y": a["y"], "what": str(a.get("what") or until), "here": True}, seen, watched=seen_at, confirmed=confirmed)
                    if isinstance(said, Gone):
                        # Look at the changed button once. A pulse or a film behind it may never stand still.
                        frame, last, recheck = eyes.latest, None, True
                        if close is not None:
                            close.cancel()
                            close = None
                        continue
                    return (Failed(f"{waited}但没有点成：{said}") if isinstance(said, Failed) else f"{waited}一出现就点了：{said}"), moved
                # When it stands still after a long time of change, it is looked at soon; when nothing has moved there for long, anywhere.
                now = time.monotonic()
                if close is None and last is not None and (now >= close_at or now - moved_at >= max(1.5, gap / 4)) and await self._is_new(base, closely, last, restless if now >= close_at + ANYWHERE_S else quiet):
                    closely, gap = last, min(15.0, gap * 1.5)  # a download goes on for half an hour
                    close, close_at = asyncio.create_task(self._is_it(last, until, None if last.jpeg_bytes == base else base, closely=True)), now + gap
                await eyes.wait(min(0.25, end - time.monotonic()))
                frame = eyes.newest(last)
                if frame is None and time.monotonic() - pulled >= 0.5:  # a small change is not announced: have a look oneself
                    frame = await eyes.pull(0.5) if eyes.fresh is not None else await eyes.last("watch")
                    pulled = time.monotonic()
            return Failed(f"盯了 {time.monotonic() - began:.0f} 秒，没有等到“{until[:60]}”。"), True
        finally:
            if close is not None:
                close.cancel()

    async def _is_new(self, base: bytes, closely: Any, last: Any, aside: Any) -> bool:
        """Is it no longer as it was at the beginning, nor as when it was last looked at closely? After a click in the same breath the
        beginning is not known: what the click was to bring may be there already in the first picture."""
        part = lambda one: asyncio.to_thread(changed_part, one, last.jpeg_bytes, aside)  # noqa: E731
        return last is not closely and (self.in_a_row and closely is None or await part(base) >= SMALLEST) and (closely is None or await part(closely.jpeg_bytes) > 0)

    async def _is_it(self, frame: Any, until: str, base: bytes | None, closely: bool = False) -> bool:
        try:
            return await self.brain.glance(frame.jpeg_bytes, until, base, **({"closely": True} if closely else {}))
        except Exception as exc:
            print(f"[free watch] {type(exc).__name__}", flush=True)
            return False

    # ---------------------------------------------------------------- finding the place
    def _at(self, x: Any, y: Any, size: tuple[int, int]) -> tuple[int, int]:
        """What the model wrote -> 0..1000."""
        x, y = self.brain.to_thousand(*place(x, y), size)
        return max(0, min(1000, round(x))), max(0, min(1000, round(y)))

    async def _aim(self, image: bytes, what: str, x: float, y: float, look: bool = True) -> tuple[float, float]:
        """The first guess or the second look? The guess is mostly right to a few points and now and then 70 off; the second look
        sometimes ends in another row, or finds three of them. macOS knows what is at each place, and that decides."""
        frame, ahead = self.rt.eyes.latest, self.aimed
        fits = lambda px, py: asyncio.to_thread(mac.aimed, px, py, frame, what)  # noqa: E731
        first, sure, blind = await fits(x, y)
        if sure:
            return x, y
        # One guess in 25 gives the height in pixels: 913 for 842 on a screen of 1080.
        high, wide = getattr(frame, "height", 0) or 0, getattr(frame, "width", 0) or 0
        if (edge := self.brain.edge) and wide > edge:
            high = high * edge / wide
        other = (x, y * 1000 / high) if high and y < high != 1000 else (x, y)
        third, sure, _ = await fits(*other)
        better = third > first and third > 1  # it has the name of what is meant: that something can be pressed there says nothing
        if not look or sure and not first:  # what it means is there, and here is nothing of the kind. Is there something here, too: look
            return other if better else (x, y)
        boxes = None
        if ahead is not None and ahead.aims_at() == (what, x, y):  # looked at already, unless that came to nothing
            await asyncio.wait([ahead.spot])
            if not ahead.spot.cancelled() and ahead.spot.result()[0] is image:
                boxes = ahead.spot.result()[2]
        if boxes is None:
            boxes = await self.brain.locate(image, what, x, y)
        inside = lambda b, p: b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]  # noqa: E731
        middle = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)  # noqa: E731
        for spot, points in ((x, y), first), (other, third):
            if (points or spot == (x, y)) and (hit := next((b for b in boxes if inside(b, spot)), None)):
                centre = middle(hit)
                return centre if (await fits(*centre))[0] >= points else spot
        rated = sorted([((await fits(*middle(b)))[0], -abs(middle(b)[1] - y) - abs(middle(b)[0] - x) / 4, middle(b), b) for b in boxes[:6]])
        if rated:
            second, _, centre, box = rated[-1]
            alone = len(boxes) == 1 or len(rated) > 1 and rated[-2][0] < second  # three switches: the one that has the name
            near = abs(centre[0] - x) <= 25 and abs(centre[1] - y) <= 15
            if second > max(first, third) and alone or second == first and len(boxes) == 1 and (near or blind or inside(box, other)):
                return centre
        return other if better else (x, y)

    # ---------------------------------------------------------------- the mouse and the keys
    def _command(self, name: str, a: dict[str, Any], size: tuple[int, int]) -> tuple[ActionCommand | None, int]:
        """(the step as it is carried out, how often)."""
        times = max(1, min(30, int(a.get("times") or 1)))
        if name == "click":
            x, y = self._at(a["x"], a["y"], size)
            verb = "double_click" if a.get("double") else "right_click" if a.get("button") == "right" else "click"
            return ActionCommand(verb, {"x": x, "y": y, **({"with": a["with"]} if verb == "click" and a.get("with") in ("cmd", "shift") else {})}, f"{verb} {x} {y} # {str(a.get('what') or '')[:80]}"), times
        if name == "type":
            text = str(a.get("text") or "")
            return ActionCommand("type", {"text": text, "replace": bool(a.get("replace"))}, f"type {json.dumps(text, ensure_ascii=False)}"), 1
        if name == "key":
            keys = _combo(str(a.get("keys") or ""))
            if len(keys) == 1 and len(keys[0]) == 1 and not keys[0].isalnum():  # "*" is another key on every keyboard: sent as the character
                return ActionCommand("type", {"text": keys[0], "loose": True}, f"type {json.dumps(keys[0])}"), times
            verb = "hotkey" if len(keys) > 1 else "press"
            return ActionCommand(verb, {"keys": keys}, f"{verb} {'+'.join(keys)}"), times
        if name == "undo":
            return ActionCommand("hotkey", {"keys": ["cmd", "z"]}, "hotkey cmd+z"), times
        if name == "scroll":
            x, y = self._at(a["x"], a["y"], size)
            n = max(50, min(20000, int(a.get("amount") or 600)))
            dx, dy = {"up": (0, -n), "down": (0, n), "left": (-n, 0), "right": (n, 0)}[a.get("direction") or "down"]
            return ActionCommand("scroll", {"x": x, "y": y, "dx": dx, "dy": dy}, f"scroll {x} {y} {dx} {dy}"), 1
        if name == "drag":
            (x1, y1), (x2, y2) = self._at(a["x1"], a["y1"], size), self._at(a["x2"], a["y2"], size)
            return ActionCommand("drag", {"x1": x1, "y1": y1, "x2": x2, "y2": y2}, f"drag {x1} {y1} {x2} {y2}"), 1
        if name in ("open_app", "open_url"):
            text = str(a.get("name") or a.get("url") or "")
            return ActionCommand(name, {"text": text}, f'{name} "{text}"'), 1
        return None, 1

    async def _users_turn(self) -> Did | None:
        """The user is at the mouse or the keys, or was since the picture: nothing is done then."""
        if self.taken or not await asyncio.to_thread(hands.free) or hands.pressed_since(self.pictured) and "touched" in self.warned:
            self.taken = True
            return Failed("用户自己在用鼠标或键盘，没有做。"), False
        if hands.pressed_since(self.pictured) and not hands.taken():  # while it was still thinking about the first step
            self.warned.add("touched")
            return Failed("用户刚才自己点了一下或按了键，屏幕可能已经变了，所以没有做。看新的截图再来。"), True
        return None

    async def _may_send(self) -> bool:
        """Only here it is waited for, when something is to go out or could: by then it is mostly known."""
        if self.order is not None and not guard.may_send():
            await asyncio.wait([self.order], timeout=5)
            if came_of(self.order):
                guard.allow_sending()
            self.order.cancel()  # keep even a negative answer until this request ends
        return guard.may_send()

    async def _carry_out(self, step: int, cmd: ActionCommand) -> ActionResult:
        hands.starting()
        result = await self.rt.executor.execute(cmd, self.rt.eyes.latest)
        if guard.WEB_SEND in (result.error or "") and self.order is None:  # "交上去" need not have sounded like sending
            self.order = asyncio.create_task(self.brain.told_to_send(self.said))
        if guard.NOT_TOLD in (result.error or "") and await self._may_send():
            result = ActionResult(cmd, False, hands.BUSY) if hands.taken() else await self.rt.executor.execute(cmd, self.rt.eyes.latest)
        await asyncio.to_thread(hands.over)
        self.rt.history.log_actions(step, cmd.raw, [result])
        return result

    async def _row(self, step: int, row: list[str], seen: Turn) -> Did:
        for n, one in enumerate(row):
            said, _ = await self._act(step, "key", {"keys": one, "here": True}, seen)
            if isinstance(said, Failed):
                return Failed(f"前 {n} 个键按了，到 {one} 停住了：{said}"), True
            await asyncio.sleep(0.03)
        return "做了，几个键都按过了。", True

    async def _act(self, step: int, name: str, a: dict[str, Any], seen: Turn, watched: Any = None, confirmed: bool = False) -> Did:
        """`here` in the arguments: the place has been looked for already, and it is to be done at once."""
        rt = self.rt
        if name == "key" and len(row := one_after_another(str(a.get("keys") or ""))) > 1:
            return await self._row(step, row, seen)
        # Meanwhile, so that it costs no time. Not when it is a matter of moments: `here` comes from _watch.
        hearing = asyncio.create_task(self._hear()) if not guard.fence and not a.get("here") and (name == "click" or name == "key" and self.played is None and len(_combo(str(a.get("keys") or ""))) == 1) else None
        if not self.brain.claude and seen.image and not a.get("here"):
            for (x, y), what in {"click": {("x", "y"): "what"}, "drag": {("x1", "y1"): "what", ("x2", "y2"): "to"}}.get(name, {}).items():
                a = {**a, **dict(zip((x, y), await self._aim(seen.image, str(a.get(what) or ""), *place(a[x], a[y]))))}
        cmd, times = self._command(name, a, seen.size)
        if cmd is None:
            return Failed(f"没有叫 {name} 的工具。"), False
        if name == "type" and (doubt := await asyncio.to_thread(self._doubt, cmd.args["text"])):
            self.warned.add(doubt[0])
            return Failed("还没有写进去：" + doubt[1]), False
        heard = await hearing if hearing is not None else None
        if (busy := await self._users_turn()) is not None:
            return busy
        news, here = await self._plays(heard)
        if here and cmd.verb == "click" and times == 1 and not self.in_a_row and "late" not in self.warned:
            # A page that took its time: this click was thought of before anybody knew, and may undo the last one, also at another
            # place: the first was in the middle of the picture, the second on the button below it.
            self.warned.add("late")
            return Again(f"这一下还没有点：{news}还需要点，就再调用一次。"), True
        spot = same_step({"name": name, "args": a})
        if name == "click" and times == 1 and self.clicked and self.clicked[0] == spot and "undone" not in self.warned:
            changed = lambda: asyncio.to_thread(mac.turned_into, cmd.args["x"], cmd.args["y"], rt.eyes.latest, self.clicked[1], str(a.get("what") or ""))  # noqa: E731
            while not (became := await changed()) and self.still and time.monotonic() - self.clicked_at < 1.6 and not rt.cancelled.is_set():
                await asyncio.sleep(0.12)  # nothing seen of the last click yet: a page may take a second to show that it plays
            if became:
                self.warned.add("undone")
                return Again(f"没有再点：刚才那一下已经起了作用，这个键现在叫“{became}”，再点就改回去了。真要点“{became}”，就再调用一次。"), True
        if name == "click" and times > 1 and self.counted == spot and "counted" not in self.warned:
            self.warned.add("counted")  # three clicks on a video, it saw it stop, and three more, and again
            return Again(f"没有再点：这里刚刚已经点过 {times} 下，都点到了。用户说的次数还没够，才再调用一次。"), True
        if name == "undo" and times == 1 and self.before and (back := await self._undo(step, cmd)) is not None:
            return back, True
        was = await asyncio.to_thread(_in_the_field) if name == "type" else (None, None)
        result, done = None, 0
        for _ in range(times):
            confirmed = confirmed and not rt.held_back()
            if not await rt.cleared() or rt.cancelled.is_set():
                break
            if done and hands.taken():
                self.taken = True
                break
            if watched is not None:  # even after a pause to let the user speak
                eyes = rt.eyes
                eyes.latest = now = eyes.since(eyes.latest)
                if now.display_id != watched.display_id:
                    return Failed("屏幕换了，没有点。"), False
                if not confirmed and now is not watched and not await asyncio.to_thread(same_spot, watched.jpeg_bytes, now.jpeg_bytes, cmd.args["x"], cmd.args["y"], 30, 12, 100):
                    return Gone(), False
            result = await self._carry_out(step, cmd)
            if not result.ok:
                break
            done += 1
            if done < times:
                await asyncio.sleep(0.25)
        if result is None:
            return Failed("用户打断了，没有做。"), False
        if not result.ok:
            return self._not_done(cmd, result.error or "", done)
        if was[1] is not None:
            field, now = await asyncio.to_thread(_in_the_field)
            if now is not None and field == was[0]:
                self.before = [*self.before[-9:], (field, was[1], now, self.asked_for)]
        self.counted = spot if name == "click" and times > 1 else None
        if name in ("click", "key", "open_url", "open_app"):
            self.warned.discard("song")  # it tried the page itself: what macOS has at hand was not it
        what = f"{f'点之前，{news}' if news else ''}做了{f' {done} 次' if times > 1 else ''}。"
        if name == "type" and (guard.may_send() or self.order is not None) and await asyncio.to_thread(guard.enter_sends) and await self._may_send():
            what += TO_BE_SENT
        if name == "type" and (fields.unread() or guard.mute()):
            what += "macOS 读不到那个框里写着什么，所以不知道字有没有进去，看截图。"
        there, switch = guard.hit()
        if there:
            if name == "click":
                if self.clicked and self.clicked[0] == spot and self.clicked[1] != there and times == 1:
                    what += f"注意：这个地方上一次点的时候叫{self.clicked[1]}，说明那一下已经起了作用，这一下可能又把它改回去了。"
                self.clicked, self.clicked_at, self.still = (spot, there), time.monotonic(), False
            what += f"{'从' if name == 'drag' else '点到的是'}{there}。"
            if switch is not None:
                await asyncio.sleep(0.12)
                on = await asyncio.to_thread(mac.switched, switch)
                what += "" if on is None else f"它现在是{'开' if on else '关'}的。"
        return what, True

    def _not_done(self, cmd: ActionCommand, error: str, done: int) -> Did:
        if error == hands.BUSY:
            self.taken = True
            return Failed("用户自己在用鼠标，没有做。"), False
        if guard.UNKNOWN_VOICE in error:
            self.unsent = True
            return Failed("没有发：不知道是不是用户说的。"), False
        if guard.NOT_TOLD in error:
            return Failed("没有发：用户没说发。字留在框里，告诉他写好了、还没发。"), False
        if (held := guard.held()) is not None:
            self.asked = (held, NOT_YET, cmd)
            return Failed(f"拦下了，没有做，先问用户：{held.question}"), False
        return Failed(f"没有做成：{error}" + (f"（前面 {done} 下做了）" if done else "")), True

    async def _undo(self, step: int, cmd: ActionCommand) -> str | None:
        """Back to what stood in the field before Ariel's last change. One change can be several to the app: marked, taken out,
        written. Pressed once, ⌘Z left the field empty. None: this is not about that field."""
        field, goal, left, when = self.before[-1]
        if when != self.asked_for:  # "撤销" after it was done: all that this request had changed here, not only the last step of it
            while len(self.before) > 1 and self.before[-2][3] == when and self.before[-2][0] == field and self.before[-2][2] == goal:
                self.before.pop()
                goal = self.before[-1][1]
        here, now = await asyncio.to_thread(_in_the_field)
        if now is None or now == goal or here != field or now != left:  # another field, or changed since by somebody else: one ordinary undo
            return None
        for _ in range(12):
            result = await self._carry_out(step, cmd)
            if not result.ok:
                return self._not_done(cmd, result.error or "", 0)[0]
            await asyncio.sleep(0.12)
            last, (there, now) = now, await asyncio.to_thread(_in_the_field)
            if there != here or now is None or hands.taken():  # the user has gone elsewhere: ⌘Z would take back something there
                break
            if now == goal:
                self.before.pop()
                return "撤销了，框里回到了你上次改动之前的样子。"
            if now == last:  # nothing more to take back
                break
        self.before.pop()
        return "按了撤销，但没有正好回到你上次改动之前的样子，看一下框里现在写着什么。"

    # ---------------------------------------------------------------- writing
    async def _type(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        if a.get("x") is None and re.fullmatch(r"[0-9+\-*/×÷−.=%() ]{1,60}", sum_ := str(a.get("text") or "")) and await asyncio.to_thread(mac.keypad):
            # A keypad is no text field: "56*78" written as text arrived as 15. Key by key it is right.
            row = [{"×": "*", "÷": "/", "−": "-", "=": "enter"}.get(k, k) for k in sum_ if k != " "]
            return await self._act(step, "key", {"keys": " ".join(row + (["enter"] if a.get("enter") and row[-1:] != ["enter"] else []))}, seen)
        if a.get("x") is not None and a.get("y") is not None or a.get("enter") or a.get("after") or a.get("before"):
            return await self._write(step, a, seen)
        return await self._act(step, "type", a, seen)

    async def _put_caret(self, step: int, a: dict[str, Any]) -> str:
        """Between the words that are named. A click there was right in 17 of 27 tries, and typing then went on at the end all the same."""
        field, now = await asyncio.to_thread(_in_the_field)
        if field is None:
            return Failed("光标不在输入框里。给出那个框的 x、y 再来。")
        if now is None:
            return Failed("macOS 读不到这个框里的字，没法按文字找。用 key 的方向键移，每次看截图。")
        if "words" not in self.warned and (named := str(a.get("after") or a.get("before") or "")) and (part := fields.too_many_words(self.said, named, bool(a.get("after")))):
            self.warned.add("words")
            return Failed(f"用户只说了“{part}”，你写的是“{named[:40]}”。照他说的那几个字再来；他就是这个意思，就原样再调用一次。")
        try:
            goal = fields.caret_goal(now, str(a.get("after") or ""), str(a.get("before") or ""), str(a.get("to") or ""), int(a.get("nth") or 0))
        except (TypeError, ValueError):
            goal = "nth 要写数字。"
        if isinstance(goal, str):
            return Failed(goal)
        left = await asyncio.to_thread(fields.move_caret, field, now, goal)
        for _ in range(3):  # where macOS cannot put it there, the arrow keys can
            if left is True or not left or abs(left) > 400:
                break
            hands.starting()
            for _ in range(abs(left)):
                if self.rt.cancelled.is_set() or hands.taken() or not (await self.rt.executor.execute(ActionCommand("press", {"keys": ["right" if left > 0 else "left"]}, "press arrow"), self.rt.eyes.latest)).ok:
                    break
            await asyncio.to_thread(hands.over)
            await asyncio.sleep(0.05)
            left = await asyncio.to_thread(fields.move_caret, field, now, goal)
        self.rt.history.log_actions(step, f"caret {json.dumps({k: a[k] for k in ('after', 'before', 'to', 'nth') if a.get(k)}, ensure_ascii=False)} -> {'OK' if left is True else 'not there'}", [])
        return "光标放好了。" if left is True else Failed("光标没能移到那里。用 key 的方向键移，每次看截图。")

    async def _into(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        """The field that is pointed at gets the keyboard: where it points, and only if that field has not got it then, where a second
        look finds one. The chat before still had the keyboard, and would have got the words."""
        what = str(a.get("into") or "输入框")
        for exact in (True, False):
            x, y = self.brain.to_thousand(*place(a["x"], a["y"]), seen.size)
            if not self.brain.claude:
                x, y = await self._aim(seen.image or b"", what, x, y, look=not exact and bool(seen.image))
            back = (x / 1000 * seen.size[0], y / 1000 * seen.size[1]) if self.brain.claude else (x, y)
            said, moved = await self._act(step, "click", {"x": back[0], "y": back[1], "what": what, "here": True}, seen)
            if isinstance(said, Failed):
                return Failed("点输入框这一步：" + said), moved
            out = said.replace("做了。", "点了框，", 1)
            for _ in range(12):  # the field takes a moment to have the keyboard
                if await asyncio.to_thread(fields.typing_somewhere) and await asyncio.to_thread(fields.field_at, x, y, self.rt.eyes.latest):
                    return out, True
                await asyncio.sleep(0.05)
            if self.brain.claude:
                break
        return (out, True) if guard.mute() else (Failed(out + "但光标没有进到那个框里，所以没有写。"), True)

    async def _write(self, step: int, a: dict[str, Any], seen: Turn) -> Did:
        """Into the field, the words, enter: what took three looks. Each part only when the one before has really been done, and in
        the field that was meant. Without words it only puts the caret somewhere."""
        only_caret, text = "text" not in a, str(a.get("text") or "")
        between = only_caret or bool(a.get("after") or a.get("before"))  # a place among the words: then all of them stay, whatever it says of replacing
        words, out = {k: v for k, v in a.items() if k == "text" or k == "replace" and not between}, ""
        doubt = not only_caret and await asyncio.to_thread(self._doubt, text)
        here = a.get("x") is not None and a.get("y") is not None
        if here and (between or not a.get("replace") and await asyncio.to_thread(fields.caret_placed) is not None):  # in that field already: a click would only move the caret away
            x, y = self.brain.to_thousand(*place(a["x"], a["y"]), seen.size)
            here = not (await asyncio.to_thread(fields.typing_somewhere) and await asyncio.to_thread(fields.field_at, x, y, self.rt.eyes.latest))
        if here and not doubt:
            out, moved = await self._into(step, a, seen)
            if isinstance(out, Failed):
                return out, moved
        if a.get("enter") and await asyncio.to_thread(guard.would_send_unasked):  # nor is it left in the box
            self.unsent = True
            return Failed("没有写，也没有发：不知道是不是用户说的。"), bool(out)
        whole = None
        if between and not doubt:
            if (busy := await self._users_turn()) is not None:
                return busy
            said = await self._put_caret(step, a)
            if isinstance(said, Failed) or only_caret:
                return (Failed(out + said + ("" if only_caret else "所以没有写。")) if isinstance(said, Failed) else out + said), True
            _, was = await asyncio.to_thread(_in_the_field)
            at = fields.caret_goal(was or "", str(a.get("after") or ""), str(a.get("before") or ""), "", int(a.get("nth") or 0))
            whole = was[:at] + text + was[at:] if was and isinstance(at, int) else None
        said, moved = await self._act(step, "type", words, seen)
        if isinstance(said, Failed):
            return Failed(out + "写字这一步：" + said), moved or bool(out)
        if whole is not None and (now := (await asyncio.to_thread(_in_the_field))[1]) is not None and "".join(now.split()) != "".join(whole.split()):
            return Failed(out + "字写进去了，但框里现在的字和要的不一样。看看框里写着什么，不对就 undo。"), True
        if not a.get("enter"):
            return out + "字写进去了。" + (TO_BE_SENT if TO_BE_SENT in said else ""), True
        if await asyncio.to_thread(guard.enter_sends) and not await self._may_send():
            return out + "字写进去了。没有按回车：用户没说发，字留在框里，等他看过说发。", True
        whole = bool(words.get("replace")) and not await asyncio.to_thread(fields.in_search_box)  # an address bar completes what is typed
        for _ in range(8):
            if holds := await asyncio.to_thread(fields.field_holds, text, whole):
                break
            await asyncio.sleep(0.05)
        if not holds:
            return Failed(out + "字打了，但 macOS 看不出框里是不是完整的这句，所以没有按回车。看一眼截图，对的话再按 enter。"), True
        pressed, _ = await self._act(step, "key", {"keys": "enter"}, seen)
        if isinstance(pressed, Failed):
            return Failed(out + "字写进去了。按回车这一步：" + pressed), True
        return out + "字写进去了，回车也按了。", True

    def _doubt(self, text: str) -> tuple[str, str] | None:
        """What is worth a second thought before it stands there. Asked about once in a request; the same words again go through."""
        there = _in_the_field()[1] or ""  # what stands there already is nobody's choice of words
        text = "\n".join(line for line in text.split("\n") if not line.strip() or line.strip() not in there)
        if fields.in_search_box():  # there it is right to write as those write who are searched
            return None
        if "tongue" not in self.warned and self._foreign(text):
            return "tongue", "这是日文，而用户说的是中文。收信的人平时用日文，就原样再调用一次；不是写给说日文的人看的，就照用户的字眼用中文写。"
        if "tongue" not in self.warned and (other := _written_otherwise(text, self.said)):
            return "tongue", f"用户说的是“{other[1]}”，你写成了“{other[0]}”。照他的字写；真要用这种写法，就原样再调用一次。"
        yours = next((w for w in re.findall(r"你的[\w]{1,4}|你自己", text) if w[:3] in self.said and w[:4] in self.said), None)
        if "you" not in self.warned and yours and re.search(r"[跟和给对让叫问]\s*(?:他|她|它|[A-Za-z]+)|告诉", self.said):
            return "you", f"“{yours[:4]}”是从用户对你说的话里照抄的，他说的“你”多半是你 Ariel，对方读到却会以为在说他自己。把它换成“Ariel”再写。只有用户明明是在说对方的东西，才原样再调用一次。"
        return None

    def _foreign(self, text: str) -> bool:
        """Japanese, for a sentence said in Chinese that asks for no Japanese? “提醒我给植物浇水” became 植物に水を与える because the
        window was Japanese."""
        said = self.said
        return bool(re.search(r"[ぁ-ゖァ-ヺ]", text)) and bool(re.search(r"[\u4e00-\u9fff]", said)) and not re.search(r"[ぁ-ゖァ-ヺ]|日文|日语|日本语|翻译|翻成|译成", said) and not any(
            run in said for run in re.findall(r"[ぁ-ゖァ-ヺー]{2,}", text))
