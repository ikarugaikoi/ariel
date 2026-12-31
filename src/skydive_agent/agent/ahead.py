"""Thinking while the user is still speaking: first the picture is read, then the words so far are thought about.

Nothing is touched for it and nothing is remembered of it. The answer is taken up only if the words are these in the end, and
the screen, the window, the field and the user's hands are as they were.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..actions import hands, mac
from . import frames

if TYPE_CHECKING:
    from .free import FreeAgent

AS_OLD = 2.0  # seconds. So old is the picture anyway when the first step is done after an answer that was asked for at the end


def place(x: Any, y: Any) -> tuple[float, float]:
    """The local model now and then writes 0.148 0.207 for 148 207: seven clicks in the top left corner."""
    x, y = float(x), float(y)
    return (x * 1000, y * 1000) if 0 < x < 1 and 0 < y < 1 else (x, y)


def _quietly(task: asyncio.Task) -> None:
    if not task.cancelled() and (exc := task.exception()):
        print(f"[free ahead] {type(exc).__name__}: {str(exc)[:120]}", flush=True)


def result(task: asyncio.Future) -> Any:
    """What came of it, if it did come."""
    return task.result() if task.done() and not task.cancelled() and not task.exception() else None


def view() -> Any:
    try:
        return mac.read_view()
    except Exception:
        return None


def same_chat(one: Any, other: Any) -> bool:
    """The same window and chat in front, not only others that look the same."""
    if one is None or other is None or one.front is None or other.front is None:
        return False  # nobody can tell
    return one.window() == other.window() and (one.front, mac.steady(one.title), one.recipient) == (other.front, mac.steady(other.title), other.recipient)


def same_view(one: Any, other: Any) -> bool:
    """And the keyboard in the same field, with the same words in it."""
    return same_chat(one, other) and (one.field is None) == (other.field is None) and (one.field is None or one.field == other.field) and one.draft == other.draft


@dataclass
class Look:
    """One picture, and what macOS says goes with it."""
    frame: Any
    place: str = ""
    view: Any = None
    at: float = 0.0


class Thought:
    """An answer to certain words on a certain look at the screen. It can be given up at any moment: it is one task, and what others
    wait for ends with it."""

    def __init__(self, me: "FreeAgent", said: str, picture: asyncio.Task):
        self.me, self.said, self.brain, self.model = me, said, me.brain.aside(), me.brain.model
        self.looked, self.reply, self.spot = (asyncio.get_running_loop().create_future() for _ in range(3))
        self.task = asyncio.create_task(self._go(picture))
        self.task.add_done_callback(_quietly)

    async def _go(self, picture: asyncio.Task) -> None:
        me = self.me
        try:
            await asyncio.wait([picture], timeout=1.5)  # it is being read: twice at once would take longer
            read, frame = result(picture), await me.rt.eyes.pull()
            if frame is None:
                return
            look = await me.look(frame)
            if read is not None and frames.same_place(read, frame) and await unchanged(me.rt.eyes, read, frame):
                look.frame = read  # the picture the model has read already
            self.looked.set_result(look)
            if me.brain.model != self.model or not me.brain.at_home:
                return
            began, reply = time.monotonic(), await self.brain.ask(me.joined(self.said, look.frame, look.place)[0])
            print(f"[free ahead] {time.monotonic() - began:.2f}s {[c['name'] for c in reply.calls]}", flush=True)
            self.reply.set_result(reply)
            if (aim := self.aims_at()) is not None:
                self.spot.set_result((look.frame.jpeg_bytes, aim, await self.brain.locate(look.frame.jpeg_bytes, *aim)))
        finally:
            for waited_for in (self.looked, self.reply, self.spot):
                if not waited_for.done():
                    waited_for.cancel()

    def aims_at(self) -> tuple[str, float, float] | None:
        """What it wants to click first, and where, if it is known by now."""
        if not self.reply.done() or self.reply.cancelled() or not (calls := self.reply.result().calls) or calls[0]["name"] != "click":
            return None
        try:
            return str(calls[0]["args"].get("what") or ""), *place(calls[0]["args"]["x"], calls[0]["args"]["y"])
        except (KeyError, TypeError, ValueError):
            return None  # it is told so when the step is to be done


class Ahead:
    """All that is got ready for one sentence."""

    def __init__(self, me: "FreeAgent"):
        self.me, self.talk, self.model, self.since = me, (me.turns, len(me.turns)), me.brain.model, time.monotonic()
        self.thought: Thought | None = None
        self.picture = asyncio.create_task(self._read())
        self.picture.add_done_callback(_quietly)

    async def _read(self) -> Any:
        frame = await self.me.rt.eyes.pull()
        if frame is not None and self.of_now():
            await self.me.brain.aside().ask(self.me.joined("", frame, "")[0], only_read=True)
        return frame

    def of_now(self) -> bool:
        """Nothing has been said or done since, and the same model thinks."""
        me = self.me
        return self.talk[0] is me.turns and self.talk[1] == len(me.turns) and self.model == me.brain.model and me.brain.at_home

    def words(self, said: str) -> None:
        if self.thought is not None and self.thought.said == said:
            return
        if self.thought is not None:
            self.thought.task.cancel()  # thought about words that were not all
        self.thought = Thought(self.me, said, self.picture) if said else None

    def end(self) -> None:
        self.picture.cancel()
        if self.thought is not None:
            self.thought.task.cancel()

    async def take(self, said: str, note: str, now: Look, new: bool) -> tuple[Any, Thought | None]:
        """What was got ready, if it holds now that the words are complete: (the picture to go on with, the thought about these words).
        `new`: the picture was really taken now, and is not an old one because none came."""
        eyes, used = self.me.rt.eyes, None
        try:
            if not self.of_now() or not new:
                print("[free ahead] not used: no new picture, or something else came in between", flush=True)
                return now.frame, None
            thought = self.thought
            if thought is not None and thought.said == said and not note:
                await asyncio.wait([thought.looked], timeout=0.4)
                if (look := result(thought.looked)) is not None:
                    other = ("place" if look.place != now.place else "window or field" if not same_view(look.view, now.view) else "a hand on it" if hands.pressed_since(look.at)
                             else "screen" if not frames.same_place(look.frame, now.frame) else "" if await unchanged(eyes, look.frame, now.frame, recent=now.at - look.at <= AS_OLD) else "picture")
                    if not other:
                        used = thought
                        print(f"[free ahead] taken up, {now.at - look.at:.2f}s old", flush=True)
                        return look.frame, thought
                    print(f"[free ahead] something changed: {other}", flush=True)
            if (read := result(self.picture)) is not None and frames.same_place(read, now.frame) and await unchanged(eyes, read, now.frame):
                print("[free ahead] only the picture", flush=True)
                return read, None
            print("[free ahead] not used", flush=True)
            return now.frame, None
        finally:  # stopped while it looked, too
            if used is None:
                self.end()


async def unchanged(eyes: frames.Eyes, one: Any, other: Any, recent: bool = False) -> bool:
    """The same picture but for what moves by itself. Within the time an answer takes anyway, only a change one would notice counts."""
    moving = await asyncio.to_thread(eyes.moving, other.ts, other.display_id)
    if recent:
        return await asyncio.to_thread(frames.changed_part, one.jpeg_bytes, other.jpeg_bytes, moving) < 0.01
    return await asyncio.to_thread(frames.same_picture, one.jpeg_bytes, other.jpeg_bytes, moving)
