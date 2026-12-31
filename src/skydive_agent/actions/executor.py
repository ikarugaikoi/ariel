# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""One step on the Mac: may it be done, do it, and did it come off.

Who moves the mouse and presses the keys is another matter (`send`): the app does (api/remote.py), or a made-up desktop in a test.
What comes before and after is the same for both, and stands here only.
"""
from __future__ import annotations

import asyncio
import math
import time
from typing import Any

from .. import local_words
from ..types import ActionCommand, ActionResult, ScreenFrame
from . import fields, guard, hands, mac

NOT_CLEARED = "SCREEN CHANGED: the earlier text could not be taken out of the field, so nothing was typed. Look again."
NOT_ARRIVED = "SCREEN CHANGED: the text did not arrive in the field; what stood there before is still there. Look again."
FIELD_CHANGED = "SCREEN CHANGED: the text field changed just before typing, so nothing was typed. Look again."
_WITH_THE_POINTER = mac.CLICKS | {"scroll"}
OPEN_S = 0.7  # an app or a page takes so long to show itself


class Executor:
    clicked: int | None = None  # the process the last step went to
    off = False  # nothing is really done: the user has switched "allow control" off

    # ---------------------------------------------------------------- what a subclass brings
    async def send(self, verb: str, args: dict[str, Any], frame: ScreenFrame | None, facts: dict[str, Any]) -> str | None:
        """The mouse or the keys. What went wrong, or None."""
        raise NotImplementedError

    def stopped(self) -> str | None:
        """Asked right before anything goes out: the user may have begun to speak, or stopped it, during the checks."""

    def going_out(self) -> None:
        """This is the moment: whatever changed on the screen before it is not its doing."""

    async def pointing(self, verb: str, at: tuple[float, float]) -> None:
        """Shown to the user: here it is done, also when the real pointer stays where it is."""

    async def say(self, text: str, ask: bool) -> None:
        """To the user."""

    async def release_keyboard(self) -> None:
        """Ariel's own box has the keyboard."""

    # ----------------------------------------------------------------
    async def execute(self, cmd: ActionCommand, frame: ScreenFrame | None) -> ActionResult:
        began = time.perf_counter()
        try:
            error = await self._execute(cmd, frame)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
        return ActionResult(cmd, error is None, error, (time.perf_counter() - began) * 1000, simulated=self.off)

    async def _execute(self, cmd: ActionCommand, frame: ScreenFrame | None) -> str | None:
        verb, args, facts = cmd.verb, cmd.args, {}
        if verb == "say":
            return await self.say(str(args.get("text", "")), bool(args.get("ask")))
        if self.off:
            return None
        if why := self.stopped():
            return why
        if verb in ("type", "press", "hotkey", "click", "double_click") and await asyncio.to_thread(mac.typing_goes_to_us):
            await self.release_keyboard()  # a command typed into our own box leaves the keyboard there
            for _ in range(12):
                await asyncio.sleep(0.04)
                if not await asyncio.to_thread(mac.typing_goes_to_us):
                    break
        if reason := await asyncio.to_thread(guard.refusal, cmd, frame, facts):
            print(f"[GUARD] not done `{cmd.raw[:120]}`: {reason}", flush=True)
            return reason
        self.clicked = facts.get("pid")
        if verb == "type":
            await asyncio.to_thread(fields.prepare_typing, facts)
        if why := self.stopped():
            return why
        self.going_out()
        if facts.get("point"):
            await self.pointing(verb, facts["point"])
        if verb == "open_app":
            return await self.open_app(str(args.get("text", "")))
        if verb == "open_url":
            return await self.open_url(str(args.get("text", "")))
        if await asyncio.to_thread(fields.press_instead_of_click, cmd, facts):
            guard.spent_yes()
            return None
        if verb in _WITH_THE_POINTER:
            return await self._point(cmd, frame, facts)
        return await self._type(cmd, frame, facts) if verb == "type" else await self._press(cmd, frame, facts)

    async def _point(self, cmd: ActionCommand, frame: ScreenFrame | None, facts: dict[str, Any]) -> str | None:
        """The pointer is the user's: it is borrowed when their hand rests, and put back where it was."""
        still, waited = (False, True) if hands.taken() else await asyncio.to_thread(hands.rest, 0.4, 5.0)
        if not still or hands.taken():
            return hands.BUSY
        if waited and (reason := await asyncio.to_thread(guard.refusal, cmd, frame, facts)):  # the page may be another one by now
            return reason
        if why := self.stopped():
            return why
        home, there = await asyncio.to_thread(mac.pointer_position), facts.get("end") or facts.get("point")
        guard.spent_yes()
        try:
            if cmd.args.get("with"):
                return await asyncio.to_thread(mac.click_with, facts["point"], cmd.args["with"])
            return await self.send(cmd.verb, cmd.args, frame, facts)
        finally:
            await asyncio.sleep(0.06)  # let the app take the click first
            if there and math.dist(await asyncio.to_thread(mac.pointer_position), there) <= hands.SHAKE:  # else the user has it
                await asyncio.to_thread(mac.return_pointer, home)

    async def _press(self, cmd: ActionCommand, frame: ScreenFrame | None, facts: dict[str, Any]) -> str | None:
        if alone := mac.only_modifiers(cmd):
            return await asyncio.to_thread(mac.tap_modifier, alone)
        guard.spent_yes()
        error = await self.send(cmd.verb, cmd.args, frame, facts)
        if cmd.verb == "hotkey":
            await asyncio.to_thread(mac.let_go)
        return error

    async def _type(self, cmd: ActionCommand, frame: ScreenFrame | None, facts: dict[str, Any]) -> str | None:
        text = str(cmd.args.get("text", "")).rstrip("\r\n")

        async def key(keys: list[str]) -> str | None:
            if why := self.stopped():
                raise InterruptedError(why)  # that is the reason, not that the field took no keys: after a cough it is tried again
            return await self.send("press", {"keys": keys}, frame, facts)
        if facts["over"] and await asyncio.to_thread(fields.marked, facts):  # what is marked has to go first: Claude's box takes nothing over it
            if await key(["delete"]) or not await asyncio.to_thread(fields.unmarked, facts):
                return NOT_CLEARED
        if facts["replace"]:  # by keys, as a person would: Claude's box ignored text typed over what accessibility had selected
            for keys, came in ((["cmd", "a"], fields.all_selected), (["delete"], fields.cleared)):
                if not await asyncio.to_thread(fields.still_there, facts, keys == ["delete"]) or await key(keys):
                    return NOT_CLEARED
                if len(keys) > 1:
                    await asyncio.to_thread(mac.let_go)
                await asyncio.sleep(0.05)
                if not await asyncio.to_thread(came, facts):
                    return NOT_CLEARED
        if not await asyncio.to_thread(fields.still_there, facts):
            return FIELD_CHANGED
        if error := self.stopped() or await self.send("type", {"text": text}, frame, facts):
            return error
        if not await asyncio.to_thread(fields.arrived, text, facts):
            return NOT_ARRIVED
        guard.spent_yes()
        fields.note_typed(text, facts)
        return None

    # ---------------------------------------------------------------- apps and pages
    async def open_app(self, name: str) -> str | None:
        """To the front, started if need be. `open -a` knows no translated names: 計算機 is Calculator."""
        said, error = name.strip().strip("\"'"), "not found"
        if not said:
            return "open_app needs a name"
        for one in dict.fromkeys(n for n in (await asyncio.to_thread(local_words.app_named, said), said) if n):
            code, error = await _run("open", "-a", one)
            if code == 0:
                await _run("osascript", "-e", f'tell application "{one.replace(chr(34), "")}" to activate', wait=False)
                await asyncio.sleep(OPEN_S)
                return None
        return f"Failed to open app {name!r}: {error or 'not found'}"

    async def open_behind(self, name: str) -> str | None:
        """Started without coming to the front."""
        code, error = await _run("open", "-g", "-a", name)
        return None if code == 0 else error or "not found"

    async def open_url(self, url: str) -> str | None:
        url = url.strip().strip("\"'")
        code, error = await _run("open", url if "://" in url else f"https://{url}")
        if code:
            return f"Failed to open URL {url!r}: {error}"
        await asyncio.sleep(OPEN_S)
        return None


async def _run(*words: str, wait: bool = True) -> tuple[int, str]:
    quiet = asyncio.subprocess.DEVNULL
    run = await asyncio.create_subprocess_exec(*words, stdout=quiet, stderr=asyncio.subprocess.PIPE if wait else quiet)
    if not wait:
        return 0, ""
    _, err = await run.communicate()
    return run.returncode or 0, err.decode(errors="replace").strip()
