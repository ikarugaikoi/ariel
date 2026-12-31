"""The user's own commands (my_commands.txt, read again when it changes): what each one does, in his words, and what is run then.

The model sees only what they do, and may choose one. What is run is what stands in the file, word for word: the model can neither
write a command nor add anything to one.
"""
from __future__ import annotations

import asyncio
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

FILE = Path(__file__).resolve().parents[3] / "my_commands.txt"
AT_ONCE_S = 2.0  # what takes longer goes on by itself, and the user hears of it when it is over
_MARK = re.compile(r"[（(]\s*(先问我?|直接)\s*[）)]\s*$")
_AROUND = re.compile(r"^(?:[嗯呃啊哦欸诶\s，,]|那个|麻烦|请|帮我|给我)+|(?:一下|吧|啊|呀|[\s。！!，,])+$")


@dataclass(frozen=True)
class Command:
    does: str
    line: str
    asks: bool = False    # only after a yes
    direct: bool = False  # said in these very words, it is run without asking the model


_known: list[Command] = []
_read_at = -1.0


def read(text: str) -> list[Command]:
    """ "把 Windows 电脑开机 = wakewin -f": what it does, and the command. "（先问）" or "（直接）" may stand behind what it does."""
    out: dict[str, Command] = {}
    for row in text.splitlines():
        does, sign, line = re.sub(r"[\u200b\ufeff]", "", row).partition("=")  # pasted along, and nobody sees them
        name, marks = does.strip(), ""
        while m := _MARK.search(name):
            name, marks = name[:m.start()].strip(), marks + m[1]
        if name and line.strip() and not name.startswith("#"):
            out[name] = Command(name, line.strip(), "先问" in marks, "直接" in marks and "先问" not in marks)
    return list(out.values())


def known() -> list[Command]:
    global _known, _read_at
    try:
        at = FILE.stat().st_mtime
        if at != _read_at:
            _known, _read_at = read(FILE.read_text(encoding="utf-8")), at
    except FileNotFoundError:
        _known, _read_at = [], -1.0
    except (OSError, ValueError) as exc:
        print(f"[COMMANDS] kept previous list: {exc}", flush=True)
    return _known


def named(which: str) -> Command | None:
    if one := next((c for c in known() if c.does == which), None):
        return one
    plain = lambda s: re.sub(r"[\W_]+", "", _MARK.sub("", s)).lower()  # noqa: E731
    alike = [c for c in known() if plain(c.does) == plain(which)]
    return alike[0] if len(alike) == 1 else None  # "音量+" and "音量-" are not the same


def said(words: str) -> Command | None:
    """One that the user wants run without the model, in the words of the list; "嗯", "帮我" and "一下" around them do not count."""
    one = named(words) or named(_AROUND.sub("", words))
    return one if one is not None and one.direct else None


async def run(one: Command) -> tuple[int, str]:
    """(0 = it worked, the last of what it wrote). As if typed into a terminal, but nobody can answer it: what asks for a password
    fails instead of waiting for ever. It goes on when Ariel is closed."""
    path = ":".join([str(Path.home() / ".local/bin"), str(Path.home() / "bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "SKYDIVE_"))}  # those are for Ariel's own Python
    with tempfile.TemporaryFile() as wrote:  # not a pipe: that would break when Ariel is closed, and the command with it
        try:
            its = await asyncio.create_subprocess_exec("/bin/zsh", "-c", one.line, cwd=Path.home(), env={**env, "PATH": path}, start_new_session=True,
                                                       stdin=asyncio.subprocess.DEVNULL, stdout=wrote, stderr=wrote)
        except OSError as exc:
            return -1, str(exc)
        code = await its.wait()
        wrote.seek(max(0, wrote.seek(0, os.SEEK_END) - 4000))
        lines = [line.strip() for line in wrote.read().decode("utf-8", "replace").splitlines() if line.strip()]
    return code, " / ".join(lines)[-300:]
