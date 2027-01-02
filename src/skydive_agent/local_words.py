"""The user's own words: names the recogniser gets wrong, names of apps, and what Ariel is called (my_words.json, read again when it
changes). And the two or three requests that need no model: "打开 X", "声音大一点"."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .endpoint import _ONSET

_HERE = Path(__file__).resolve().parents[2]
# Until there is a list of one's own, the example is used: without any, Ariel would not know her own name.
_FILE = next((p for p in (_HERE / "my_words.json", _HERE / "my_words.example.json") if p.exists()), _HERE / "my_words.json")
_Fixes = list[tuple[re.Pattern[str], str]]


@dataclass(frozen=True)
class _Words:
    fixes: _Fixes = field(default_factory=list)              # put right whichever model heard it
    aliases: dict[str, str] = field(default_factory=dict)    # what the user says -> the app on this Mac
    hot: list[str] = field(default_factory=list)             # names the good recogniser is told to expect
    quick_only: _Fixes = field(default_factory=list)         # put right only for the quick recogniser
    names: list[str] = field(default_factory=list)           # Ariel's own, and how they are misheard
    called: tuple[re.Pattern[str], re.Pattern[str]] | None = None

    @classmethod
    def read(cls, table: dict[str, Any]) -> "_Words":
        """The headings are sentences for the user; what is under them is known by a word in each."""
        def part(word: str, empty: Any) -> Any:
            return next((v for k, v in table.items() if k.startswith(word)), empty)
        fixes = lambda d: [(re.compile(k, re.I | re.A), v) for k, v in d.items()]  # noqa: E731
        names = [str(n) for n in part("它的名字", [])]
        one = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        # At the start or after a last comma it is a call; "搜索 Ariel" and "Ariel 的歌" are about something else.
        called = (re.compile(rf"^(?:(?:嘿|喂|哎|诶|嗨|hey|hi|ok)[\s,，]*)?(?:{one})(?![a-z])(?!\s*(?:的|是谁|是什么|和|跟|与))(?:[\s,，。.!！?？、~～]|酱|呀|啊)*", re.I),
                  re.compile(rf"[,，]\s*(?:{one})(?:[\s。.!！?？~～]|啊|呀)*$", re.I)) if one else None
        return cls(fixes(part("听写纠错", {})), {k.lower(): v for k, v in part("应用别名", {}).items()}, [str(w) for w in part("热词", [])], fixes(part("只给快速", {})), names, called)


_words, _read_at = _Words(), -1.0


def words() -> _Words:
    global _words, _read_at
    try:
        at = _FILE.stat().st_mtime
        if at != _read_at:
            _read_at = at  # a file with a slip in it is complained of once
            _words = _Words.read(json.loads(_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError, AttributeError, TypeError, re.error) as exc:  # it must not break listening: the list before stays, all of it
        print(f"[WORDS] kept previous list: {exc}", flush=True) if not isinstance(exc, FileNotFoundError) else None
    return _words


def fix_transcript(text: str, *, quick: bool = True) -> str:
    known = words()
    for pattern, right in [*known.fixes, *(known.quick_only if quick else [])]:
        text = pattern.sub(right, text)
    return _RUN.sub(lambda m: _whole(m[0]), text)


def hotwords() -> list[str]:
    return words().hot


def strip_name(text: str) -> str:
    """"Ariel，打开设置" -> "打开设置". Being called is welcome, never required."""
    called = words().called
    if called is None:
        return text
    text = called[0].sub("", text.strip(), count=1)
    # "搜索，Ariel" and "输入：你好，Ariel" end with the name as content.
    return text if re.search(r"搜|找|输入|键入|写|打字|打上|打一句|说|讲|问|告诉|回复|叫", text) else called[1].sub("", text)


def called(text: str) -> bool:
    """"Ariel，打开设置": somebody means Ariel, whoever it is."""
    called = words().called
    return bool(called and called[0].match(_ONSET.sub("", text.strip())))


def maybe_called(text: str) -> bool:
    """The quick model writes "Aiel？" for the name; worth asking the better one."""
    text = re.sub("[ぁ-ゖ]", lambda m: chr(ord(m[0]) + 96), text)  # ありえる -> アリエル
    text = re.sub(r"^(?:嘿|喂|哎|诶|嗨|hey|hi|ok)?\W*", "", _ONSET.sub("", text.strip()), flags=re.I)
    head = (re.match(r"[a-z]+", text, re.I) or re.match(r"\w{1,3}", text))
    return bool(head) and any(SequenceMatcher(None, head[0].lower(), n.lower()).ratio() >= .6 for n in words().names)


def only_called(text: str) -> bool:
    """Just the name, nothing asked yet."""
    return bool(text.strip()) and not re.sub(r"[\W_]+", "", strip_name(text)) and strip_name(text) != text.strip()


# ---------------------------------------------------------------- apps

# Nicknames. The names an app goes by in Chinese and Japanese are read from the app itself.
_NICKNAMES = {"谷歌浏览器": "Google Chrome", "chrome": "Google Chrome", "safari浏览器": "Safari", "设置": "System Settings", "settings": "System Settings", "system preferences": "System Settings",
              "飞书": "Lark", "feishu": "Lark", "网易云音乐": "NeteaseMusic", "vscode": "Visual Studio Code", "vs code": "Visual Studio Code", "code": "Visual Studio Code",
              "wps": "wpsoffice", "wps office": "wpsoffice", "powerpoint": "wpsoffice", "ppt": "wpsoffice", "画板": "Freeform", "白板": "Freeform"}


def _browser() -> str | None:
    """The one that opens web pages on this Mac."""
    from AppKit import NSWorkspace
    from Foundation import NSURL
    url = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.URLWithString_("https://example.com"))
    return Path(str(url.path())).stem if url else None


def app_named(name: str) -> str | None:
    """The app the user means, by the name of its file. None: no such app is known here."""
    key = name.strip().lower()
    if key in ("浏览器", "网页浏览器", "browser"):
        return _browser()
    real = words().aliases.get(key, _NICKNAMES.get(key, key)).lower()
    return _apps().get(real) or _spaceless.get(_tight(real))


# "回 …" and "返回 …" are not among them: 回邮件 is to answer one, 返回设置 is a page inside an app.
_OPEN = re.compile(
    r"^(?:嗯|呃|啊|哦|那个|在?后台|在?后面|请|麻烦你?|帮我|给我|你|再|先|现在|[,，、。\s])*(?:打开|开启|启动|切换到|切换回|切到|切回|切去|回到|跳到|跳回|换到|换回|open|switch to|go back to|back to|launch)(?:一下)?\s*(?:那个|这个)?\s*"
    r"(.+?)\s*(?:这个)?(?:应用程序|应用|软件|程序|app)?(?:的?(?:那边|这边|那里|这里|窗口|界面)|的)?(?:去)?(?:一下|吧|啊|呗)?[\s。.!！,，]*$", re.I)
_installed: dict[str, str] = {}
_spaceless: dict[str, str] = {}  # the same without spaces: "Sound Source" is SoundSource
_spelled: dict[str, str] = {}    # of the names in Latin letters, how they are written
_RUN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]+(?: [A-Za-z]+)+(?![A-Za-z0-9])")


def _tight(name: str) -> str:
    return re.sub(r"\s+", "", name).lower()


def _whole(run: str) -> str:
    """A name that was heard in pieces: "X Code", "E B Mac", "Open Code". An app only where it is written like a name, with capitals:
    "any desk" is two words. What the user says often, in any case."""
    parts, often, out, i = run.split(" "), {_tight(w): w for w in hotwords()}, [], 0
    _apps()
    while i < len(parts):
        for n in range(min(4, len(parts) - i), 1, -1):
            piece = parts[i:i + n]
            key = "".join(piece).lower()
            if name := often.get(key) or (_spelled.get(key) if all(p != p.lower() for p in piece) else None):
                out.append(name)
                i += n
                break
        else:
            out.append(parts[i])
            i += 1
    return " ".join(out)


def _in_english(app: Path) -> set[str]:
    """FindMy.app is written "Find My"."""
    from Foundation import NSDictionary
    table = NSDictionary.dictionaryWithContentsOfFile_(str(app / "Contents/Resources/InfoPlist.loctable")) or {}
    found = (NSDictionary.dictionaryWithContentsOfFile_(str(app / "Contents/Info.plist")) or {}, table.get("en") or {})
    return {str(d[k]).strip() for d in found for k in ("CFBundleDisplayName", "CFBundleName") if d.get(k)}


def _other_names(app: Path) -> list[str]:
    """What the app calls itself in Chinese and Japanese: the user says 计算器, the Mac shows 計算機, the file is Calculator."""
    from Foundation import NSDictionary
    out: list[str] = []
    try:
        inside = app / "Contents/Resources"
        table = NSDictionary.dictionaryWithContentsOfFile_(str(inside / "InfoPlist.loctable")) or {}
        for lang in ("ja", "zh_CN", "zh-Hans", "zh_TW", "zh-Hant"):
            words = table.get(lang) or NSDictionary.dictionaryWithContentsOfFile_(str(inside / f"{lang}.lproj/InfoPlist.strings")) or {}
            out += [str(words[k]).strip() for k in ("CFBundleDisplayName", "CFBundleName") if words.get(k)]
    except Exception:
        pass
    return [n for n in out if n]


def _apps() -> dict[str, str]:
    """Lower-cased file name, the name shown and the Chinese names -> .app path name."""
    if not _installed:
        from Foundation import NSFileManager
        fm = NSFileManager.defaultManager()
        for root in ("/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities", str(Path.home() / "Applications")):
            for item in sorted(Path(root).glob("*.app")):
                _installed.setdefault(item.stem.lower(), item.stem)
                if re.fullmatch(r"[A-Za-z ]{4,}", item.stem):
                    _spelled.setdefault(_tight(item.stem), next((n for n in _in_english(item) if " " in n and _tight(n) == _tight(item.stem)), item.stem))
                for name in (str(fm.displayNameAtPath_(str(item))).removesuffix(".app"), *_other_names(item)):
                    _installed.setdefault(name.lower(), item.stem)
        for name in ("Finder", *_other_names(Path("/System/Library/CoreServices/Finder.app"))):
            _installed.setdefault(name.lower(), "Finder")
        _installed.setdefault("safari", "Safari")
        for name, real in _installed.items():
            _spaceless.setdefault(_tight(name), real)
    return _installed


def match_open_app(goal: str) -> str | None:
    """App name for a plain "open X" request when X is certain; anything else goes to the model."""
    m = _OPEN.match(goal.strip())
    return app_named(m[1].strip(' "“”「」')) if m else None


def also_called(app: str) -> list[str]:
    """The names the user has for an app that goes by another one on this Mac: Codex is in the app ChatGPT. What is only a way of
    mishearing a name is left out: of the words in the list of names, those that stand in the list of words the user says."""
    aliases, said = words().aliases, {w.lower(): w for w in hotwords()}
    return [said[name] for name, real in aliases.items() if name in said and real.lower() == app.strip().lower() != name]


def wants_background(goal: str) -> bool:
    return bool(re.search(r"后台|在后面", goal))


def is_no(goal: str) -> bool:
    return bool(re.fullmatch(r"(?:嗯|呃|啊|哦|[,，、\s])*(?:不用|不要|不行|不可以|别|算了|取消|不|别动|别按|先别|no|cancel)(?:了|吧|啊|呀|按|动|发)*[\s。.!！]*", goal.strip(), re.I))


# ---------------------------------------------------------------- the volume

_POLITE = re.compile(r"^(?:嗯|呃|啊|哦|那个|请|麻烦|帮我|给我|你|再|稍微|在|去|[,，、\s])+")
_VOLUME = "set volume output volume ((output volume of (get volume settings)) {} 12)"
_FIXED = tuple((re.compile(p, re.I), what, script) for p, what, script in (
    (r"(?:把)?(?:声音|音量)(?:调)?(?:大|高)(?:一点儿?|点儿?|一些)?|大声(?:一)?点儿?", "volume up", _VOLUME.format("+")),
    (r"(?:把)?(?:声音|音量)(?:调)?(?:小|低)(?:一点儿?|点儿?|一些)?|小声(?:一)?点儿?", "volume down", _VOLUME.format("-")),
    (r"(?:打开)?静音", "mute", "set volume with output muted"),
    (r"取消静音|关闭静音", "unmute", "set volume without output muted"),
))


def match_volume(goal: str) -> tuple[str, str] | None:
    """(what it is, AppleScript) when the whole request is about nothing else."""
    text = re.sub(r"(?:一下)?(?:吧|啊|呀|哦|呗)?[\s。.!！,，]*$", "", _POLITE.sub("", goal.strip()))
    return next(((what, script) for rx, what, script in _FIXED if rx.fullmatch(text)), None)


def join_speech(first: str, more: str) -> str:
    """Put a sentence back together that a pause had cut in two. What ends in 别 or 不要 goes on without a comma: the model took "先别，打开
    Safari" for a change of mind and opened it every time, "先别 打开 Safari" never."""
    first = re.sub(r"[。.，,、！!\s]+$", "", first) if more else first
    between = " " if re.search(r"(?:先(?:别|不[要用]?)|(?:^|[，,。…\s])(?:别|不要))…*$", first) else "，"
    return f"{first}{between}{more}" if first and more else first or more
