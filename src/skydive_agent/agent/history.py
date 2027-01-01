"""What Ariel saw and did, for looking into it later: `history.txt` and the screenshots in `frames/`. Nothing of it goes to a model."""
from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from ..config import SUPPORT, ContextConfig
from ..types import ActionResult, ScreenFrame, format_ts

_LOW_WATER = 0.85     # past a limit it is cut down to this much of it, so that the folder is not looked through at every picture
_AGE_CHECK_S = 60.0
_TEXT_CHECK_S = 3600.0
_SEQ = re.compile(r"seq_(\d+)_")
_STAMP = re.compile(r"^(?:\[|===.*? )(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")


@dataclass(frozen=True)
class Keep:
    """How many screenshots stay, and for how long the text does. 0 = no such limit. The newest `least` pictures stay whatever the limits say."""
    files: int = 4000
    size: int = 200 << 20
    age_s: float = 0.0
    least: int = 64
    text_s: float = 0.0

    @classmethod
    def of(cls, ctx: ContextConfig) -> "Keep":
        return cls(int(ctx.frame_retention_max_files), int(ctx.frame_retention_max_bytes), max(0.0, float(ctx.frame_retention_max_age_hours)) * 3600, int(ctx.frame_retention_min_keep), max(0.0, float(ctx.keep_text_days)) * 86400)


class HistoryStore:
    def __init__(self, runs_dir: str | Path = "runs", session_id: str = "desktop", keep: Keep = Keep()):
        self.session_id, self.keep = session_id, keep
        root = Path(runs_dir).expanduser()
        try:
            (root / session_id / "frames").mkdir(parents=True, exist_ok=True)
        except OSError:
            root = SUPPORT / "runs"
            (root / session_id / "frames").mkdir(parents=True, exist_ok=True)
        self.frames_dir = root / session_id / "frames"
        self.history_path = root / session_id / "history.txt"
        self._lock = threading.Lock()
        self._checked_at = time.time()
        found = self._frames()
        self._count, self._size = len(found), sum(size for _, _, size in found)
        self.last_frame_seq = max((int(m[1]) for _, name, _ in found if (m := _SEQ.match(name))), default=0)
        self._text, self._text_checked_at = threading.Lock(), float("-inf")
        self._write(f"=== {session_id} {format_ts()} ===")
        self.prune()

    async def expire(self) -> None:
        """While the session is idle there may be no writes for days."""
        while self.keep.text_s > 0:
            await asyncio.sleep(_TEXT_CHECK_S)
            await asyncio.to_thread(self._write)

    def _write(self, *lines: str) -> None:
        """A full disk is no reason not to do what was asked."""
        with self._text:
            try:
                if self.keep.text_s > 0 and time.monotonic() - self._text_checked_at > _TEXT_CHECK_S:
                    self._text_checked_at = time.monotonic()
                    self._forget(time.time() - self.keep.text_s)
                if not lines:
                    return
                with self.history_path.open("a", encoding="utf-8") as fh:
                    fh.write("".join(line.rstrip("\n") + "\n" for line in lines))
            except OSError as exc:
                print(f"[HISTORY] not written: {exc}", flush=True)

    def _forget(self, before: float) -> None:
        """What was said and done before that goes. The lines are in the order of time; one without a time belongs to the one above."""
        if not self.history_path.exists():
            return
        oldest = datetime.fromtimestamp(before).strftime("%Y-%m-%d %H:%M:%S")
        young = lambda line: (m := _STAMP.match(line)) is not None and m[1] >= oldest  # noqa: E731
        with self.history_path.open(encoding="utf-8", errors="replace") as old:
            if young(old.readline()):
                return
            new = self.history_path.with_name("history.new.txt")
            with new.open("w", encoding="utf-8") as fh:
                for line in old:
                    if young(line):
                        fh.write(line)
                        fh.writelines(old)
        new.replace(self.history_path)

    def _frames(self) -> list[tuple[int, str, int]]:
        """(when, name, size), the oldest first."""
        found = []
        try:
            with os.scandir(self.frames_dir) as rows:
                for one in rows:
                    if one.name.startswith("seq_") and one.name.endswith(".jpg"):
                        try:
                            st = one.stat()
                        except OSError:
                            continue
                        found.append((st.st_mtime_ns, one.name, st.st_size))
        except OSError:
            pass
        return sorted(found)

    def prune(self, now: float | None = None) -> int:
        """The oldest screenshots go; returns how many."""
        keep, now = self.keep, time.time() if now is None else now
        with self._lock:
            found = self._frames()
            count, size, gone = len(found), sum(s for _, _, s in found), 0
            most = int(keep.files * _LOW_WATER) if 0 < keep.files < count else count
            largest = int(keep.size * _LOW_WATER) if 0 < keep.size < size else size
            oldest = int((now - keep.age_s) * 1e9) if keep.age_s > 0 else 0
            for at, name, bytes_ in found:
                if count <= max(1, keep.least) or not (count > most or size > largest or at < oldest):
                    break
                try:
                    (self.frames_dir / name).unlink(missing_ok=True)
                except OSError:
                    continue
                count, size, gone = count - 1, size - bytes_, gone + 1
            self._count, self._size, self._checked_at = count, size, now
        return gone

    def save_frame(self, frame: ScreenFrame, *, label: str = "frame") -> None:
        name = f"seq_{frame.seq:04d}_{label}_{datetime.fromtimestamp(frame.ts).strftime('%Y%m%d_%H%M%S_%f')[:-3]}.jpg"
        try:
            (self.frames_dir / name).write_bytes(frame.jpeg_bytes)
        except OSError as exc:
            print(f"[HISTORY] picture not kept: {exc}", flush=True)
            return
        with self._lock:
            self._count, self._size = self._count + 1, self._size + len(frame.jpeg_bytes)
        self._write(f"[{format_ts(frame.ts)}] [SCREENSHOT:{label}] seq={frame.seq} size={frame.width}x{frame.height} file=frames/{name}")
        keep = self.keep
        if 0 < keep.files < self._count or 0 < keep.size < self._size or keep.age_s > 0 and time.time() - self._checked_at >= _AGE_CHECK_S:
            self.prune()

    def log_user_input(self, text: str, *, source: str) -> None:
        self._write(f"[{format_ts()}] [USER:{source}] {text}")

    def log_actions(self, step: int, raw: str, results: list[ActionResult]) -> None:
        self._write(f"[{format_ts()}] [ACTION step={step}]", *(
            f"  - [{format_ts(r.finished_at)}] {r.command.raw} -> {'OK' if r.ok else f'ERR({r.error})'} ({r.elapsed_ms:.1f}ms){' [dry-run]' if r.simulated else ''}" for r in results),
            *([] if results or not raw.strip() else [f"  - {raw.strip()}"]))

    def read_tail(self, lines: int = 40) -> str:
        try:
            return "\n".join(self.history_path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
        except OSError:
            return ""
