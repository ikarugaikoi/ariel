"""Ariel's hands are the app's: it moves the mouse and presses the keys, and says whether it did."""
from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any

from ..actions import scope, screens
from ..actions.executor import Executor
from ..sending import surely
from ..types import ActionCommand, ActionResult, ScreenFrame

if TYPE_CHECKING:
    from .session import AppSession

RESUMED = "REFUSED: voice resumed"
INTERRUPTED = "SCREEN CHANGED: the user began to speak, so nothing was done. Look at the new screenshot."
_SHOWS_A_WINDOW = ("open_app", "open_url", "click", "double_click", "press", "hotkey")  # perhaps on another display


class AppHands(Executor):
    def __init__(self, session: "AppSession"):
        self.session = session

    # ---------------------------------------------------------------- whether it may go out now
    def stopped(self) -> str | None:
        if self.session.voice.blocked():
            return RESUMED
        return INTERRUPTED if self.session.runtime.held_back() else None

    def going_out(self) -> None:
        self.session.runtime.dispatched_at = time.time()
        self.session.voice.begun()

    async def pointing(self, verb: str, at: tuple[float, float]) -> None:
        if self.session.shows_cursor:
            await self.session.emit("cursor.move", x=at[0], y=at[1], verb=verb)

    async def execute(self, cmd: ActionCommand, frame: ScreenFrame | None) -> ActionResult:
        """Ariel's eyes go where its step went, e.g. to the display Safari opened on."""
        session = self.session
        watch = cmd.verb in _SHOWS_A_WINDOW and session.runtime.look_at is not None and len(await asyncio.to_thread(screens.displays)) > 1
        before = await asyncio.to_thread(screens.front_window) if watch else None
        result = await super().execute(cmd, frame)
        for _ in range(3):
            if result.error != RESUMED or not await session.voice.settled():  # a cough: once more
                break
            result = await super().execute(cmd, frame)
        if watch and result.ok:
            now = await asyncio.to_thread(screens.front_window)
            own = "click" not in cmd.verb or now is None or self.clicked in (None, now[0])  # another app came forward: that was the user's hand
            if now and own and now[2] and now[2] != session.display_id and (cmd.verb in ("open_app", "open_url") or before is None or now[:2] != before[:2]):
                await session.look_at(now[2])
        return result

    # ---------------------------------------------------------------- the mouse and the keys
    async def send(self, verb: str, args: dict[str, Any], frame: ScreenFrame | None, facts: dict[str, Any]) -> str | None:
        places = {}
        for x, y in (("x", "y"), ("x1", "y1"), ("x2", "y2")):
            if x in args:
                places[x], places[y] = await asyncio.to_thread(screens.point, args[x], args[y], frame)
        rest = {k: v for k, v in args.items() if k in ("dx", "dy", "text", "keys")}
        if verb == "type" or verb in ("press", "hotkey") and surely(scope.now().request) is not True:  # "发吧" is for whatever box the user has just written in; a "可以" is not
            rest["app"] = facts.get("app")  # what was looked at: Companion may have the keyboard while this one is in front
        error = await self.session.command({"do": "press" if verb == "hotkey" else verb, **places, **rest})
        scope.now().covered = "Companion" in (error or "")
        return error

    # ---------------------------------------------------------------- what the user sees and hears of it
    async def say(self, text: str, ask: bool) -> None:
        await self.session.say(text, ask)

    async def release_keyboard(self) -> None:
        await self.session.emit("focus.release")

    async def open_app(self, name: str) -> str | None:
        await self.session.emit("say", text=f"正在打开 {name}")
        return await super().open_app(name)

    async def open_url(self, url: str) -> str | None:
        await self.session.emit("say", text=f"正在打开 {url.split('://')[-1].split('/')[0][:40]}")
        return await super().open_url(url)
