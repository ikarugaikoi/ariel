"""The brain's log holds what the user said and what was typed: a new file every day, and the old ones go after a while."""
from __future__ import annotations

import os
import re
import stat
import threading
import time
from datetime import date
from pathlib import Path

CHECK_S = 600.0


def _day(at: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(at))


def turn_over(log: Path, days: float, now: float | None = None) -> bool:
    """If `log` was begun on another day it becomes brain-<the day it was last written>.log, and a new one takes its place, also for
    stdout and stderr, which the app has opened on it. Files older than `days` are deleted."""
    now = time.time() if now is None else now
    rotated = re.compile(rf"{re.escape(log.stem)}-([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})(?:-[0-9]+)?{re.escape(log.suffix)}")
    for old in log.parent.iterdir():
        if not (match := rotated.fullmatch(old.name)):
            continue
        try:
            date.fromisoformat(match[1])
            info = old.lstat()
        except (ValueError, FileNotFoundError):
            continue
        if stat.S_ISREG(info.st_mode) and info.st_mtime < now - days * 86400:
            old.unlink(missing_ok=True)
    begun = log.stat()
    if _day(begun.st_birthtime) == _day(now):
        return False
    aside = log.with_name(f"{log.stem}-{_day(begun.st_mtime)}{log.suffix}")
    log.replace(aside if not aside.exists() else aside.with_name(f"{aside.stem}-{int(now)}{log.suffix}"))
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    for out in (1, 2):
        os.dup2(fd, out)
    os.close(fd)
    return True


def keep(log: Path, days: float) -> threading.Thread | None:
    """Looks after it as long as the brain runs. Not when stdout is something else, a terminal or a test."""
    try:
        if days <= 0 or os.path.samestat(os.fstat(1), log.stat()) is False:
            return None
    except OSError:
        return None

    def look_after() -> None:
        while True:
            try:
                turn_over(log, days)
            except OSError as exc:
                print(f"[LOG] {exc}", flush=True)
            time.sleep(CHECK_S)
    thread = threading.Thread(target=look_after, daemon=True)
    thread.start()
    return thread
