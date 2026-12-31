# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""What is passed around: a picture of the screen, a step, what came of it, and events."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


def format_ts(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts if ts is not None else time.time()).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


@dataclass(frozen=True)
class ScreenFrame:
    """One picture of one display, and where that display is."""
    jpeg_bytes: bytes
    width: int
    height: int
    seq: int = 0
    ts: float = field(default_factory=time.time)
    display_bounds: tuple[int, int, int, int] | None = None
    display_id: int | None = None


@dataclass(frozen=True)
class ActionCommand:
    """One step. Places are 0..1000 of the display from the left and from the top."""
    verb: str
    args: dict[str, Any]
    raw: str


@dataclass(frozen=True)
class ActionResult:
    command: ActionCommand
    ok: bool = True
    error: str | None = None
    elapsed_ms: float = 0.0
    simulated: bool = False
    finished_at: float = field(default_factory=time.time)


@dataclass(frozen=True)
class EngineEvent:
    type: str
    data: dict[str, Any]
