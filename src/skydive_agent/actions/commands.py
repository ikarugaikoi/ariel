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
    try:
        return read(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        print(f"[COMMANDS] cannot read list: {exc}", flush=True)
        return []


def named(which: str) -> Command | None:
    """The menu omits the marks. Only spaces may differ in the name itself."""
    entries = known()
    name = _MARK.sub("", which).strip()
    if exact := next((c for c in entries if c.does == name), None):
        return exact
    matches = [c for c in entries if "".join(c.does.split()) == "".join(name.split())]
    return matches[0] if len(matches) == 1 else None


def said(words: str) -> Command | None:
    """Speech may add spaces and a polite request. Signs in a name count."""
    def plain(s: str) -> str:
        return re.sub(r'[\s，,。！!、…“”「」"]|(?<=[a-z])-(?=[a-z])', "", s.lower().rstrip(" ."))

    if "?" in words or "？" in words:
        return None
    entries = known()
    for name in (words, _AROUND.sub("", words)):
        exact = next((c for c in entries if c.does == name), None)
        key = plain(name)
        matches = [exact] if exact else [c for c in entries if plain(c.does) == key]
        if len(matches) > 1:  # keep punctuation that distinguishes two names
            spelled = "".join(name.split()).lower().rstrip("。.!！…")
            matches = [c for c in matches if "".join(c.does.split()).lower() == spelled]
        if matches:
            return matches[0] if len(matches) == 1 and matches[0].direct else None
    return None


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
