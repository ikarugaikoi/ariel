"""Several displays: which one Ariel looks at, where that is, and what is open on the others."""
from __future__ import annotations

import time
from typing import Any

current: int = 0  # the display in the latest screenshot; 0 = not known yet

NAMES = {"up": "上面", "down": "下面", "left": "左边", "right": "右边"}


_known: tuple[float, dict[int, tuple[float, float, float, float]]] = (0.0, {})


def displays() -> dict[int, tuple[float, float, float, float]]:
    global _known
    if time.monotonic() - _known[0] < 2.0:  # asking takes 30 ms, and screens are not plugged in that often
        return _known[1]
    _known = (time.monotonic(), _read_displays())
    return _known[1]


def _read_displays() -> dict[int, tuple[float, float, float, float]]:
    import Quartz
    _, ids, n = Quartz.CGGetActiveDisplayList(16, None, None)
    out = {}
    for d in ids[:n]:
        b = Quartz.CGDisplayBounds(d)
        out[int(d)] = (b.origin.x, b.origin.y, b.size.width, b.size.height)
    return out


def at(x: float, y: float, all_: dict[int, Any]) -> int:
    return next((d for d, (l, t, w, h) in all_.items() if l <= x < l + w and t <= y < t + h), 0)


def bounds(frame: Any) -> tuple[float, float, float, float]:
    """Where on the desk the display of this picture is (left, top, width, height), as it is now."""
    import Quartz
    shown = getattr(frame, "display_id", None)
    if not (isinstance(shown, int) and shown > 0) and getattr(frame, "display_bounds", None):
        return tuple(map(float, frame.display_bounds))
    b = Quartz.CGDisplayBounds(shown if isinstance(shown, int) and shown > 0 else Quartz.CGMainDisplayID())
    if b.size.width <= 0:
        raise LookupError("that display is gone")
    return b.origin.x, b.origin.y, b.size.width, b.size.height


def point(x: float, y: float, frame: Any) -> tuple[float, float]:
    """0..1000 of the picture -> the place on the desk. The far edge belongs to this display, not to the next."""
    left, top, w, h = bounds(frame)
    part = lambda v, size: min(max(0.0, min(1000.0, float(v))) / 1000 * size, size - 1)  # noqa: E731
    return left + part(x, w), top + part(y, h)


def towards(way: str, here: int, all_: dict[int, Any]) -> int:
    """The nearest display in that direction. 0 when there is none."""
    centre = {d: (l + w / 2, t + h / 2) for d, (l, t, w, h) in all_.items()}
    if here not in centre:
        return 0
    x, y = centre[here]
    best = []
    for d, (a, b) in centre.items():
        dx, dy = a - x, b - y
        along, across = {"up": (-dy, dx), "down": (dy, dx), "left": (-dx, dy), "right": (dx, dy)}[way]
        if d != here and along > 0 and along >= abs(across) * 0.5:
            best.append((along + 2 * abs(across), d))
    return min(best)[1] if best else 0


def where(d: int, here: int, all_: dict[int, Any]) -> str:
    """What the user would call that display, seen from this one."""
    for way in ("up", "down", "left", "right"):
        if towards(way, here, all_) == d:
            return NAMES[way]
    (l, t, w, h), (l2, t2, w2, h2) = all_[here], all_[d]
    dx, dy = l2 + w2 / 2 - l - w / 2, t2 + h2 / 2 - t - h / 2
    return NAMES["right" if dx > 0 else "left"] if abs(dx) >= abs(dy) else NAMES["down" if dy > 0 else "up"]


def windows() -> list[tuple[int, int, str, tuple[float, float, float, float]]]:
    """(process, window, app name, frame) of ordinary windows, front to back."""
    import Quartz
    from .mac import own_window
    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or ():
        b = w["kCGWindowBounds"]
        if w.get("kCGWindowLayer") == 0 and w.get("kCGWindowAlpha", 1) > 0.05 and b["Width"] >= 150 and b["Height"] >= 100 and not own_window(w):
            out.append((int(w["kCGWindowOwnerPID"]), int(w["kCGWindowNumber"]), str(w.get("kCGWindowOwnerName") or ""), (b["X"], b["Y"], b["Width"], b["Height"])))
    return out


def aside(spot: tuple[float, float] | None, frame: Any) -> Any:
    """What is not looked at while something is waited for: which cells of the picture (180 x 320) lie outside the window at this place
    (0..1000), or without a place the one in front. A figure before it, a chat beside it and a meter behind it change all the time
    (Companion asleep in the corner, and each of her "z" drew the eyes away). None: the whole screen counts."""
    import numpy as np
    import Quartz
    from .mac import front_pid, own_window
    try:
        left, top, w, h = bounds(frame)
        at_, front = point(*spot, frame) if spot else None, None if spot else front_pid()
        out, above = np.ones((180, 320), dtype=bool), []
        for one in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or ():
            b, layer, pid = one["kCGWindowBounds"], int(one.get("kCGWindowLayer", 0)), int(one["kCGWindowOwnerPID"])
            x, y, wide, high = b["X"], b["Y"], b["Width"], b["Height"]
            if not 0 <= layer < 1000 or own_window(one) or one.get("kCGWindowAlpha", 1) <= 0.05 or layer > 0 and wide >= 0.9 * w and high >= 0.9 * h:  # the pointer is a window too, on top of all; the last: a clear pane over everything
                continue
            cells = np.zeros_like(out)
            cells[max(0, int((y - top) / h * 180)):max(0, round((y + high - top) / h * 180)), max(0, int((x - left) / w * 320)):max(0, round((x + wide - left) / w * 320))] = True
            if x <= at_[0] < x + wide and y <= at_[1] < y + high if at_ else pid == front and layer == 0 and wide >= 150 and high >= 100:
                for whose, other in above:
                    if whose != pid:  # its own menus and dialogs belong to it
                        cells &= ~other
                out &= ~cells
                if at_ and layer == 0:  # what floats over the place (a bubble, a hint) is looked at with the window under it, and no further
                    break
            else:
                above.append((pid, cells))
        return None if out[5:].all() else out
    except Exception:
        pass
    return None


def display_of(frame: tuple[float, float, float, float], all_: dict[int, Any]) -> int:
    """The display that shows most of a window."""
    l, t, w, h = frame

    def shared(b: Any) -> float:
        return max(0.0, min(l + w, b[0] + b[2]) - max(l, b[0])) * max(0.0, min(t + h, b[1] + b[3]) - max(t, b[1]))
    best = max(all_, key=lambda d: shared(all_[d]), default=0)
    return best if best and shared(all_[best]) > 0 else 0


def front_window() -> tuple[int, int, int] | None:
    """(process, window, display) of the window the user would call the current one."""
    from .mac import front_pid
    try:
        pid, all_ = front_pid(), displays()
        return next(((p, n, display_of(f, all_)) for p, n, _, f in windows() if p == pid), None)
    except Exception:
        return None


def open_on(d: int, all_: dict[int, Any]) -> list[str]:
    names: list[str] = []
    for _, _, name, frame in windows():
        if name and name not in names and display_of(frame, all_) == d:
            names.append(name)
    return names[:4]


def others() -> str:
    """The same for the free mode: “右边的屏幕：Safari、LINE；下面的屏幕：没有窗口”; "" with one screen."""
    try:
        all_ = displays()
        if current not in all_ or len(all_) < 2:
            return ""
        return "；".join(f"{where(d, current, all_)}的屏幕：{'、'.join(open_on(d, all_)) or '没有窗口'}" for d in all_ if d != current)
    except Exception:
        return ""


def elsewhere() -> str:
    """“右边”, when the window in front is on a screen that the picture does not show; else ""."""
    try:
        all_, window = displays(), front_window()
        return where(window[2], current, all_) if window and window[2] and window[2] != current and window[2] in all_ and current in all_ else ""
    except Exception:
        return ""


def named(words: str) -> int:
    """The screen the model means by “右边”; 0 when there is none."""
    all_ = displays()
    if current not in all_:
        return 0
    way = next((k for k, name in NAMES.items() if name in words or k in words.lower()), "")
    return next((d for d in all_ if d != current and where(d, current, all_) == NAMES.get(way)), 0) or (towards(way, current, all_) if way else 0)
