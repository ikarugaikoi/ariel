"""Whose hands are on the mouse and the keyboard.

The user: "我如果上手了，他就不要跟我抢鼠标了". Ariel waited until the mouse had been still for 0.4 s and then took it, again
at every step, 14 times in 54 s, while the user was trying to put things right by hand. It is as with a car that steers
itself: whoever takes the wheel has it. Before Ariel's first step it waits for the hands to rest, since people still move
the mouse while they say what they want. From then on a click, a key, or the pointer taken elsewhere ends the request.
"""
from __future__ import annotations

import math
import threading
import time
from typing import Any, Callable

from . import mac

BUSY = "the user is using the mouse; nothing was done"
FAR = 60.0    # points: further than a hand that only rests on the mouse, or a table that shakes, moves the pointer
SHAKE = 6.0

_pressed_at = 0.0                        # the user's last click or key
_acted_at = 0.0                          # Ariel's first step of this request; 0 = none yet
_left: tuple[float, float] | None = None  # where the pointer was when Ariel's last step was over
_over_at = 0.0                           # when that was
_typed_at = 0.0                          # when a dictation's last words went in
_on_escape: Callable[[], None] = lambda: None
_tap: Any = None                         # None: this process may not listen, so only the time of the last click or key is known


def begin() -> None:
    """A new request."""
    global _acted_at, _left
    _acted_at, _left = 0.0, None


def pressed() -> None:
    global _pressed_at
    _pressed_at = time.time()


def last_press() -> float:
    """When the user last clicked or typed. Without the listener macOS gives one time for everybody's: what came after Ariel's
    last step was over cannot be Ariel's. And a dictation only types, so a click is always the user's."""
    global _pressed_at
    if _tap is None:
        at = mac.user_acted_at()
        if at <= _typed_at + 0.05:
            at = mac.clicked_at()
        if at > _over_at + 0.05:
            _pressed_at = max(_pressed_at, at)
    return _pressed_at


def pressed_since(at: float) -> bool:
    return last_press() > at


def starting() -> None:
    """Ariel's click or key goes out now."""
    global _acted_at
    _acted_at = _acted_at or time.time()


def over() -> None:
    global _left, _over_at
    _left, _over_at = mac.pointer_position(), time.time()


def typed() -> None:
    """A dictation's words went in just now. They are no step of Ariel's, but without the listener their keys would pass for the
    user's: every correction was given up as soon as the field was a little late."""
    global _typed_at
    _typed_at = time.time()


def taken() -> bool:
    """The user has clicked, typed or moved the pointer away since Ariel began."""
    if not _acted_at:
        return False
    return last_press() > _acted_at or _left is not None and math.dist(_left, mac.pointer_position()) > FAR


def rest(quiet_s: float = 0.4, limit_s: float = 6.0) -> tuple[bool, bool]:
    """(the hands are still, it had to wait). A pointer that only trembles is still."""
    now = time.monotonic()
    if time.time() - last_press() >= quiet_s and not mac.mouse_busy(quiet_s):
        return True, False
    at, since, end = mac.pointer_position(), now, now + limit_s
    while (now := time.monotonic()) < end:
        here, turns = mac.pointer_position(), mac.turning(quiet_s)
        if turns and not _acted_at:
            pressed()  # the page is not where it was: look again. Later on it may be Ariel's own scrolling
        if math.dist(at, here) > SHAKE or time.time() - last_press() < quiet_s or turns:
            at, since = here, now
        elif now - since >= quiet_s:
            return True, True
        time.sleep(0.03)
    return False, True


def free() -> bool:
    """May Ariel take the mouse and the keyboard now? Waits for the hands before its first step, never after."""
    return not taken() if _acted_at else rest()[0]


def watch(on_escape: Callable[[], None] | None = None) -> bool:
    """Notes from now on when the user clicks or types: only that it happened, not which key and not where; Esc alone is told."""
    global _tap, _on_escape
    _on_escape = on_escape or _on_escape
    if _tap is not None:
        return True
    ready = threading.Event()

    def listen() -> None:
        global _tap
        try:
            import Quartz
            clicks = (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventRightMouseDown, Quartz.kCGEventOtherMouseDown)

            def came(_proxy: Any, kind: int, event: Any, _info: Any) -> Any:
                try:
                    if kind in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
                        Quartz.CGEventTapEnable(tap, True)
                    elif by_hand(Quartz, kind in clicks, event):
                        pressed()
                        if kind not in clicks and Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode) == 53 and not Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat):
                            _on_escape()
                except Exception:
                    pass
                return event

            mask = Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown)
            for k in clicks:
                mask |= Quartz.CGEventMaskBit(k)
            tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap, Quartz.kCGEventTapOptionListenOnly, mask, came, None)
            if tap is None:
                return
            Quartz.CFRunLoopAddSource(Quartz.CFRunLoopGetCurrent(), Quartz.CFMachPortCreateRunLoopSource(None, tap, 0), Quartz.kCFRunLoopCommonModes)
            Quartz.CGEventTapEnable(tap, True)
            if not Quartz.CGEventTapIsEnabled(tap):  # without the permission it is made all the same, and hears nothing
                return
            _tap = tap
            ready.set()
            Quartz.CFRunLoopRun()
        finally:
            _tap = None
            ready.set()

    threading.Thread(target=listen, name="ariel-hands", daemon=True).start()
    ready.wait(1.0)
    return _tap is not None


def by_hand(q: Any, click: bool, event: Any) -> bool:
    """Not Ariel's own, not a program that types (dictation puts its words in with ⌘V), and not a click on Ariel itself."""
    if q.CGEventGetIntegerValueField(event, q.kCGEventSourceUserData) in mac.OURS:
        return False
    if not click:
        return q.CGEventGetIntegerValueField(event, q.kCGEventSourceUnixProcessID) == 0
    window = q.CGEventGetIntegerValueField(event, q.kCGMouseEventWindowUnderMousePointer)
    rows = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionIncludingWindow, window) if window else None
    return not any(mac.own_window(w) for w in rows or ())
