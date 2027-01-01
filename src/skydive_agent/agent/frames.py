"""Ariel's eyes: the pictures the app sends, a picture taken now, what is always moving, and whether a step has shown any effect."""
from __future__ import annotations

import asyncio
import inspect
import io
import time
from collections import deque
from dataclasses import replace
from functools import lru_cache
from typing import Any, Awaitable, Callable

import numpy as np
from PIL import Image

from ..types import ScreenFrame
from .history import HistoryStore

SMALLEST = 0.0002  # so much of the screen has to look different for a change: one small switch


def fit(frame: ScreenFrame, most: int, quality: int = 65) -> ScreenFrame:
    """The picture, no wider or higher than this."""
    if most <= 0 or max(frame.width, frame.height) <= most:
        return frame
    try:
        with Image.open(io.BytesIO(frame.jpeg_bytes)) as im:
            scale = most / max(im.size)
            if scale >= 1:
                return frame
            small, out = im.convert("RGB").resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS), io.BytesIO()
            small.save(out, "JPEG", quality=quality)
            return replace(frame, jpeg_bytes=out.getvalue(), width=small.width, height=small.height)
    except Exception:
        return frame


# ---------------------------------------------------------------- comparing two pictures

@lru_cache(maxsize=24)
def _thumb(jpg: bytes) -> Any:
    with Image.open(io.BytesIO(jpg)) as im:
        im.draft("RGB", (640, 360))
        small = np.asarray(im.convert("RGB").resize((320, 180), Image.BOX), dtype=np.int16)
    small.flags.writeable = False
    return small


def changed_part(before: bytes, after: bytes, moving: Any = None) -> float:
    """How much of the screen looks different, down to a single small switch. The menu bar with its clock is left out."""
    apart = np.abs(_thumb(before) - _thumb(after)).max(axis=2) >= 24
    if moving is not None:
        apart &= ~moving
    return float(np.count_nonzero(apart[5:])) / apart[5:].size


def _open(jpeg: bytes) -> Image.Image:
    return Image.open(io.BytesIO(jpeg))


def small(jpeg: bytes) -> Any:
    """Small and grey, to be compared with `alike`. None: no picture."""
    try:
        return np.asarray(_open(jpeg).convert("L").resize((160, 90)), dtype="int16")
    except Exception:
        return None


def alike(one: Any, other: Any) -> bool:
    """The same screen but for a blinking cursor or the clock?"""
    return one is not None and other is not None and int((abs(one - other) > 14).sum()) <= 3


def nothing_new(before: bytes, after: bytes) -> bool:
    """Not one letter of difference: less than a small mark, a caret, a digit of the clock."""
    try:
        one, other = (np.asarray(_open(p).convert("L").resize((1280, 720)), dtype="int16") for p in (before, after))
    except Exception:
        return False
    return int((abs(one - other) > 24).sum()) <= 4


def same_picture(one: bytes, other: bytes, moving: Any = None) -> bool:
    """Not one letter of difference and not one dot in another colour, leaving out the menu bar and what moves by itself (of 180 x 320)."""
    try:
        a, b = (np.asarray(_open(p).convert("RGB").resize((1280, 720)), dtype="int16") for p in (one, other))
    except Exception:
        return False
    apart = abs(a - b).max(axis=2) > 24
    apart[:20] = False
    if moving is not None:
        apart &= ~moving.repeat(4, axis=0).repeat(4, axis=1)
    return int(apart.sum()) <= 4


def same_spot(one: bytes, other: bytes, x: float, y: float, wide: int = 90, high: int = 60, most: int = 130) -> bool:
    """Around this place (of 1000) the two pictures show the same. A caret that blinks there is less than a tick in a box."""
    try:
        a, b = (np.asarray(im.crop((x * im.width / 1000 - wide, y * im.height / 1000 - high, x * im.width / 1000 + wide, y * im.height / 1000 + high)).convert("RGB"), dtype="int16")
                for im in map(_open, (one, other)))
    except Exception:
        return False
    return a.shape == b.shape and int((abs(a - b).max(axis=2) > 32).sum()) <= most


def same_place(one: ScreenFrame, other: ScreenFrame) -> bool:
    """Two pictures of the same screen."""
    return (one.width, one.height, one.display_id, one.display_bounds) == (other.width, other.height, other.display_id, other.display_bounds)


def later(f: ScreenFrame, than: ScreenFrame | None) -> bool:
    """Taken after `than`, on the same display."""
    return than is None or (f.ts > than.ts and (than.display_id is None or f.display_id in (None, than.display_id)))


# ----------------------------------------------------------------

class Eyes:
    """`fresh` takes a picture now; `shown` gives the last one the app has sent by itself. Either may be missing."""
    AT_LEAST_S = 0.4  # so long a picture from after a step is waited for, where none can be asked for

    def __init__(self, history: HistoryStore, *, fresh: Callable[[], Awaitable[ScreenFrame | None]] | None = None, shown: Callable[[], ScreenFrame | None] | None = None,
                 stopped: Callable[[], bool] = lambda: False):
        self.history, self.fresh, self.shown, self.stopped = history, fresh, shown, stopped
        self.latest: ScreenFrame | None = None
        self.seq = history.last_frame_seq
        self.changed = asyncio.Event()                     # another picture has come
        self._queue: list[ScreenFrame] = []                # what has come while a task runs, until somebody has looked at it
        self._recent: deque[ScreenFrame] = deque(maxlen=16)

    def begin(self) -> None:
        """A new request: what was seen for the one before is of no use."""
        self._queue.clear()
        self.changed.clear()

    def note(self, frame: ScreenFrame, busy: bool) -> None:
        """Every changed picture passes here, also while idle: kept to know what is always moving."""
        self._recent.append(frame)
        if busy:
            if not self._queue or frame.jpeg_bytes != self._queue[-1].jpeg_bytes:
                self._queue = [*self._queue[-23:], frame]
            self.changed.set()

    def keep(self, frame: ScreenFrame, label: str) -> ScreenFrame:
        """The picture that is gone by from now on; it is put on file."""
        self.seq += 1
        self.latest = replace(frame, seq=self.seq)
        self.history.save_frame(self.latest, label=label)
        return self.latest

    async def pull(self, within: float = 0.9) -> ScreenFrame | None:
        """A picture taken now, asked for from the app. None: it did not come in time."""
        if self.fresh is None:
            return None
        try:
            raw = self.fresh()
            return await asyncio.wait_for(raw, within) if inspect.isawaitable(raw) else raw
        except Exception:
            return None

    async def last(self, label: str) -> ScreenFrame | None:
        """What was sent last, however old it is."""
        try:
            frame = await asyncio.to_thread(self.shown) if self.shown is not None else None
        except Exception as exc:
            print(f"[SCREEN] {exc}", flush=True)
            frame = None
        return self.keep(frame, label) if frame is not None else self.latest

    async def wait(self, longest: float) -> None:
        """Until another picture comes, at most so long."""
        if self._queue:
            return
        self.changed.clear()
        try:
            await asyncio.wait_for(self.changed.wait(), timeout=max(0.01, longest))
        except TimeoutError:
            pass

    def since(self, frame: ScreenFrame) -> ScreenFrame:
        """Even a change too small to wake the watcher may have been right on the button."""
        return max((f for f in self._recent if later(f, frame)), key=lambda f: f.ts, default=frame)

    def newest(self, than: ScreenFrame | None) -> ScreenFrame | None:
        """The latest queued picture of the same display that is newer than this one; the queue is used up."""
        queued, self._queue = [f for f in self._queue if later(f, than)], []
        return max(queued, key=lambda f: f.ts, default=None)

    def moving(self, until: float, display: Any) -> Any:
        """Where the screen has kept changing by itself up to now (a video, an animation). That says nothing about a step of ours.

        A page sliding in or a list scrolled for a moment is over in less than 1.2 s and does not count. When most of the screen is
        moving, everything counts.
        """
        frames = [f for f in self._recent if until - 2.5 <= f.ts <= until and (display is None or f.display_id in (None, display))]
        if len(frames) < 5:
            return None
        times, first, last = np.zeros((23, 40), int), np.full((23, 40), np.inf), np.zeros((23, 40))
        for a, b in zip(frames, frames[1:]):
            apart = np.pad(np.abs(_thumb(a.jpeg_bytes) - _thumb(b.jpeg_bytes)).max(axis=2) >= 24, ((0, 4), (0, 0)))
            cells = apart.reshape(23, 8, 40, 8).any(axis=(1, 3))
            times += cells
            first[cells] = np.minimum(first[cells], b.ts)
            last[cells] = b.ts
        area = np.pad((times >= 4) & (last - first >= 1.2) & (last >= until - 0.6), 1)
        area = np.logical_or.reduce([np.roll(area, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)])[1:-1, 1:-1]
        if not area.any() or area.mean() > 0.5:
            return None
        return area.repeat(8, axis=0).repeat(8, axis=1)[:180]

    async def _at_rest(self, seen: ScreenFrame, moving: Any, longest: float) -> ScreenFrame:
        """The page has begun to change: the picture once it has been still for 80 ms, or as it is after `longest`."""
        began = still = time.monotonic()
        while (now := time.monotonic()) - still < 0.08 and now - began < longest:
            await self.wait(0.08 - (now - still))
            if raw := self.newest(seen):
                if await asyncio.to_thread(changed_part, seen.jpeg_bytes, raw.jpeg_bytes, moving) >= SMALLEST:
                    still = time.monotonic()
                seen = raw
            elif self.stopped():
                break
        return seen

    async def answered(self, before: ScreenFrame, label: str, patience: float, *, since: float) -> ScreenFrame | None:
        """After a step done at `since`: the screen once the page has answered and come to rest, or the last look at it.

        Looking 0.1 s after a click showed the old page. So it clicked again, that click was refused because the page had
        changed by then, and two equal clicks made it stop and think for 1-10 s. Nearly every everyday job went that way.
        """
        earlier = [f for f in self._queue if later(f, before) and f.ts <= since]
        before = max(earlier, key=lambda f: f.ts, default=before)  # what changed before the step is no answer to it
        moving = await asyncio.to_thread(self.moving, before.ts, before.display_id)
        end, pulled, looked = time.monotonic() + patience, time.monotonic(), None
        while (left := end - time.monotonic()) > 0 and not self.stopped():
            await self.wait(min(left, 0.15))
            raw = self.newest(before)
            if raw is None and self.fresh is not None and time.monotonic() - pulled >= 0.15 and (left := end - time.monotonic()) > 0:
                raw, pulled = await self.pull(left), time.monotonic()  # a small switch is too little to be announced: have a look oneself
            if raw is None or raw.ts <= since or not later(raw, before):
                continue
            looked = raw
            if await asyncio.to_thread(changed_part, before.jpeg_bytes, raw.jpeg_bytes, moving) >= SMALLEST:
                return self.keep(await self._at_rest(raw, moving, 0.5), label)
        return self.keep(looked, label) if looked is not None else None

    async def after(self, label: str) -> ScreenFrame | None:
        """The screen as it is from now on. One from before would show the switch as it was."""
        now, end, last = time.time(), time.monotonic() + self.AT_LEAST_S, None
        if (raw := await self.pull()) is not None and raw.ts > now:
            return self.keep(raw, label)
        while self.shown is not None:
            try:
                last = await asyncio.to_thread(self.shown) or last
            except Exception:
                pass
            if last is not None and last.ts > now or time.monotonic() >= end:
                break
            await asyncio.sleep(0.04)
        return self.keep(last, label) if last is not None else self.latest
