# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""One conversation with Ariel: a request comes in, is worked on, and may be stopped at any moment. What is done is up to the model
(free.py); only what needs no thought at all goes without it, because it is there at once.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Awaitable, Callable

from ..actions import commands, guard, media
from ..actions.executor import Executor
from ..config import AppConfig
from ..intent import only_plays, says_it_plays, wants_playing
from ..local_words import match_open_app, match_volume, only_called, strip_name, wants_background
from ..llm.client import LLM
from ..types import ActionCommand, EngineEvent
from .frames import Eyes
from .free import FreeAgent
from .history import HistoryStore, Keep
from .steps import Failed

SUPERSEDED = "superseded_by_new_input"
_BY_THE_USER = ("user_esc", "user_stop", "voice_cancelled", "control_off")


class Runtime:
    def __init__(self, cfg: AppConfig, *, llm: LLM, executor: Executor, eyes: Eyes | None = None, history: HistoryStore | None = None):
        self.cfg, self.llm, self.executor = cfg, llm, executor
        self.history = history or HistoryStore(cfg.context.runs_dir, cfg.context.desktop_memory_id, Keep.of(cfg.context))
        self.eyes = eyes or Eyes(self.history)
        self.eyes.stopped = lambda: self.cancelled.is_set()
        self.on_event: Callable[[EngineEvent], Awaitable[None]] | None = None
        self.look_at: Callable[[int], Awaitable[bool]] | None = None  # (display) -> True once that display is on view
        self.cancelled = asyncio.Event()
        self.may_go_on = asyncio.Event()  # cleared while the user is speaking
        self.may_go_on.set()
        self.still_speaking: Callable[[], bool] = lambda: False
        self.voice_blocked: Callable[[], bool] = lambda: False
        self.voice_begun: Callable[[], None] = lambda: None  # acted on, or asked about: a cough must not send the same words again
        self.voice_known = True  # the words of this request are known to be the user's
        self.said_at = float("inf")  # when they began to be spoken; typed ones are said when they are sent
        self.dispatched_at: float | None = None  # when the last step went out
        self.goal: str | None = None  # what is being worked on
        self._task: asyncio.Task[dict[str, Any]] | None = None
        self._ending: asyncio.Task[None] | None = None  # the one before, until it has really ended
        self._wished: tuple[bool, float] | None = None  # that a video plays (True) or stops, and when that was said
        self.free = FreeAgent(self)

    # ---------------------------------------------------------------- state
    @property
    def is_idle(self) -> bool:
        return self._task is None or self._task.done()

    def held_back(self) -> bool:
        """Asked again at the very moment of sending: the checks in between take 0.1-0.5 s, enough to begin a sentence."""
        return self.cancelled.is_set() or not self.may_go_on.is_set()

    def set_soft_pause(self, paused: bool) -> None:
        """While the user speaks nothing goes out. What runs is not lost: it may have been a cough."""
        (self.may_go_on.clear if paused else self.may_go_on.set)()

    async def cleared(self) -> bool:
        """Before anything is done: not while the user is speaking. False: that took so long that it is not done at all."""
        for waited in range(5):
            try:
                await asyncio.wait_for(self.may_go_on.wait(), timeout=6.0)
                return True
            except TimeoutError:
                if not self.still_speaking():  # forgotten, not still speaking
                    break
        self.may_go_on.set()
        return False

    async def emit(self, kind: str, **data: Any) -> None:
        if self.on_event is not None:
            await self.on_event(EngineEvent(kind, data))

    # ---------------------------------------------------------------- a request
    async def submit_text(self, text: str, *, source: str = "text", wait: bool = True) -> dict[str, Any]:
        goal = text.strip()
        if not goal:
            raise ValueError("empty input text")
        await self.stop_current(reason=SUPERSEDED)
        self.may_go_on.set()
        self.eyes.begin()
        self.goal = goal
        self.history.log_user_input(goal, source=source)
        self._task = asyncio.create_task(self._work(goal, source))
        return await self.finished() if wait else {"status": "started", "goal": goal}

    async def finished(self) -> dict[str, Any]:
        """What came of the request that is being worked on."""
        task = self._task
        if task is None:
            return {"status": "stopped", "goal": None}
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.cancelled():
                return {"status": "stopped", "goal": None}
            raise

    async def stop_current(self, reason: str = "user_stop") -> None:
        if reason in _BY_THE_USER or reason.startswith("nack:"):
            self.call_off()
        if self._ending is None or self._ending.done():
            task, self._task = self._task, None
            if task is None or task.done():
                if reason != SUPERSEDED:  # what was thought ahead is about the very words that come now
                    self.free.not_ready()
                return
            self._ending = asyncio.create_task(self._end(task, reason))
        await asyncio.shield(self._ending)  # it ends properly also when whoever wanted it to is stopped meanwhile

    async def _end(self, task: asyncio.Task[Any], reason: str) -> None:
        self.cancelled.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.cancelled.clear()
        self.may_go_on.set()
        self.goal = None
        self.free.not_ready()
        if reason != SUPERSEDED:
            self.call_off()  # also what it has kept for the next words in its last moment
        await self.emit("task.stopped", reason=reason)

    def call_off(self) -> None:
        """The user stopped everything, however: by a word, with Esc, in the app. Nothing of it may be answered or gone on with later."""
        self.free.drop()

    async def _work(self, goal: str, source: str) -> dict[str, Any]:
        """Whatever happens in it, it ends, and the next sentence finds Ariel ready."""
        began, status, told, steps = time.monotonic(), "error", "", 0
        try:
            status, told, steps = await self._quick(goal) or await self.free.run(strip_name(goal) or goal, source)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[ERROR] {type(exc).__name__}: {str(exc)[:300]}", flush=True)
            told = "出了点问题，这件事没做成。你再说一遍试试。"
        if told:
            say = ActionCommand("say", {"text": told, "ask": self.free.asked is not None}, f"say {json.dumps(told, ensure_ascii=False)}")
            self.history.log_actions(steps, say.raw, [await self.executor.execute(say, None)])
            await self.free.delivered()
        self.goal = None
        await self.emit("task.completed", status=status, goal=goal)
        print(f"[free] {status} in {time.monotonic() - began:.1f}s, {steps} looks", flush=True)
        return {"status": status, "goal": goal, "total_steps": steps, "message": told}

    # ---------------------------------------------------------------- before the words are complete
    def get_ready(self, said: str = "") -> None:
        """The user is speaking to an idle Ariel, and these are the words so far."""
        if self.cfg.agent.think_ahead and self.is_idle and not only_called(said):
            self.free.get_ready(strip_name(said) or said)

    # ---------------------------------------------------------------- without the model
    async def _quick(self, goal: str) -> tuple[str, str, int] | None:
        """ "打开 Safari", "暂停", "声音大一点". The model is told of it, so that it knows what "它" is afterwards."""
        if only_called(goal):
            return "completed", "在，你说。", 1
        said = strip_name(goal) or goal
        if self.free.asked is not None or guard.fence or self.executor.off:  # a test may not reach past its own window, on no way
            return None
        guard.doubt_voice(False)
        for way in (self._users_own, self._open_app, self._play, self._volume):
            if (did := await way(said)) is not None:
                self.free.heard(said, str(did) or "（做好了）")
                return "completed", did + did.detail if isinstance(did, Failed) else did, 1
        return None

    async def _users_own(self, said: str) -> str | None:
        """One of the user's commands, said as it stands in the list."""
        one = commands.said(said)
        if one is None or not self.voice_known or self.voice_blocked():
            return None
        did, _ = await self.free.execute(1, one, direct=True)
        return did if isinstance(did, Failed) else f"{'好了' if did.startswith('执行完了') else '在做了'}：{one.does}。"

    async def _open_app(self, said: str) -> str | None:
        name = await asyncio.to_thread(match_open_app, said)
        if name is None or self.voice_blocked():
            return None
        if wants_background(said):
            self.voice_begun()
            error = await self.executor.open_behind(name)
            return f"没能在后台打开 {name}：{error}" if error else f"{name} 已在后台打开。"
        cmd = ActionCommand("open_app", {"text": name}, f'open_app "{name}"')
        done = await self.executor.execute(cmd, self.eyes.latest)
        self.history.log_actions(1, cmd.raw, [done])
        return "" if done.ok else None  # let the model try

    async def _play(self, said: str) -> str | None:
        """ "暂停", "继续播放", and "现在没在放" right after: macOS is told so. No picture, no click, no model."""
        now, before = time.monotonic(), self._wished
        if (wish := wants_playing(said)[0]) is not None:
            self._wished = (wish, now)
        want = only_plays(said)
        if want is None and before is not None and now - before[1] < 120 and says_it_plays(said) == (not before[0]):
            want = before[0]  # it is still not as the user had asked
            self._wished = (want, now)
        if want is None:
            return None
        found = await asyncio.to_thread(media.look)
        if found is None or not (await asyncio.to_thread(media.in_view, found) or not want and found.playing) or self.voice_blocked():  # what sounds behind other windows can be stopped, not started
            return None
        if found.playing == want:
            return f"{'视频' if '视频' in said or found.title else '它'}{'正在放' if want else '已经是暂停的'}。"
        self.voice_begun()
        after = await asyncio.to_thread(media.set_playing, want)
        self.history.log_actions(1, f"play_video {want}", [])
        return "" if after is not None and after.playing == want else None  # that player does not listen to macOS: the usual way

    async def _volume(self, said: str) -> str | None:
        found = match_volume(said)
        if found is None or self.voice_blocked():
            return None
        self.voice_begun()
        quiet = asyncio.subprocess.DEVNULL
        run = await asyncio.create_subprocess_exec("/usr/bin/osascript", "-e", found[1], stdout=quiet, stderr=quiet)
        self.history.log_actions(1, found[0], [])
        return "音量没调成。" if await run.wait() else ""

    async def aclose(self) -> None:
        await self.stop_current(reason="shutdown")
        for watching in list(self.free.watching):  # the commands themselves go on
            watching.cancel()
        self.free.not_ready()
