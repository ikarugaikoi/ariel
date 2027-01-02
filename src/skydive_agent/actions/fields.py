"""Text fields: where the caret stands, putting it between two words, and whether what was typed has arrived."""
from __future__ import annotations

import re
import time
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Callable

from . import mac, scope, screens


def _units(text: str) -> int:
    """macOS counts in halves of 32 bits: 😀 is two."""
    return len(text.encode("utf-16-le")) // 2


def _parts(value: str, span: tuple[int, int]) -> tuple[str, str, str] | None:
    """What stands before the caret, what is marked, what comes after."""
    raw, (start, length) = value.encode("utf-16-le"), span
    if start < 0 or length < 0 or 2 * (start + length) > len(raw):
        return None  # this app counts in another way
    return tuple(raw[a:b].decode("utf-16-le", "ignore") for a, b in ((0, 2 * start), (2 * start, 2 * (start + length)), (2 * (start + length), len(raw))))


def _steps(text: str) -> int:
    """How often an arrow key has to be pressed to get past it: 👨‍👩‍👧 is one step."""
    from Foundation import NSString
    whole, at, n = NSString.stringWithString_(text), 0, 0
    while at < whole.length():
        at, n = sum(whole.rangeOfComposedCharacterSequenceAtIndex_(at)), n + 1
    return n


def _nearly(want: str, now: str) -> bool:
    """All of it but for quotes, dots and spaces that the app has set its own way."""
    want, now = mac.letters(want), mac.letters(now)
    if not want or want in now:
        return True
    same = sum(m.size for m in SequenceMatcher(None, want[-600:], now[-1200:], autojunk=False).get_matching_blocks())
    n = min(len(want), 600)
    return same >= n - n // 100


# ---------------------------------------------------------------- the caret

def _select(el: Any, start: int, length: int) -> bool:
    from ApplicationServices import AXUIElementSetAttributeValue, AXValueCreate, kAXValueCFRangeType
    return AXUIElementSetAttributeValue(el, "AXSelectedTextRange", AXValueCreate(kAXValueCFRangeType, (start, length))) == 0


def where_caret(el: Any, value: str | None) -> str:
    """Between which words the caret stands. It blinks: half of the pictures do not show it. Empty where macOS does not say."""
    try:
        parts = _parts(value, span) if value and value.strip() and (span := mac.span_of(el)) is not None else None
    except Exception:
        parts = None
    if parts is None:
        return ""
    before, marked, after = (p.replace("\n", "⏎") for p in parts)
    if marked:
        return f"选中了“{marked if len(marked) <= 40 else marked[:18] + '…' + marked[-18:]}”"
    if not after.strip("⏎"):
        return "光标在这些字的最后面"
    return f"光标在“{before[-6:]}”和“{after[:6]}”中间" if before else "光标在这些字的最前面"


def _pids(app: str) -> list[int]:
    from AppKit import NSRunningApplication
    return [a.processIdentifier() for a in NSRunningApplication.runningApplicationsWithBundleIdentifier_(app)]


def _around_caret(app: str) -> tuple[str, str, str] | None:
    """Of the field of `app` (bundle id) that has the keyboard; None when macOS cannot say. A panel can have the keyboard while
    another program is in front: then macOS names the field of that other program, and the app itself has to be asked."""
    try:
        from ApplicationServices import AXUIElementCreateApplication, AXUIElementCreateSystemWide, AXUIElementGetPid, AXUIElementSetMessagingTimeout
        pids, desk = _pids(app), AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(desk, 0.4)  # for every question of this process: the words wait for the answer
        el = mac.attr(desk, "AXFocusedUIElement")
        if el is None or AXUIElementGetPid(el, None)[1] not in pids:
            el = next((e for p in pids if (e := mac.attr(AXUIElementCreateApplication(p), "AXFocusedUIElement")) is not None), None)
        value = mac.attr(el, "AXValue") if el is not None else None
        return _parts(value, span) if isinstance(value, str) and (span := mac.span_of(el)) is not None else None
    except Exception:
        return None


def before_caret(app: str) -> str | None:
    """The text in front of the caret; None also when something is marked."""
    parts = _around_caret(app)
    return parts[0] if parts and not parts[1] else None


def over_a_marked_text(app: str) -> bool:
    """Something is marked there: what is typed now would take its place."""
    parts = _around_caret(app)
    return bool(parts and parts[1])


def wake(app: str, wanted: Callable[[], bool], patience: float = 3.0) -> bool:
    """A program may not say what stands in its fields before it is asked to, and the word it listens to can change with any update.
    So none is taken for granted: what counts is that the field can be read afterwards. Chromium takes two seconds. False: it
    cannot be read, whatever the program is asked. True also when nobody wants to know any more."""
    if _around_caret(app) is not None:
        return True
    for every in (False, True):
        took = {pid: mac.wake(pid, again=True, every=every) for pid in _pids(app)}
        deadline = time.monotonic() + patience
        while wanted() and time.monotonic() < deadline:
            if _around_caret(app) is not None:
                print(f"[dictation] the field can be read now ({'every word' if every else 'its own word'})", flush=True)
                return True
            time.sleep(.1)
            took |= {pid: mac.wake(pid, again=True) for pid, ok in took.items() if not ok}  # it may only just be starting
        if every:
            for pid in _pids(app):
                mac.let_sleep(pid)
        if not wanted():
            return True
    print("[dictation] the field cannot be read, whatever it is asked", flush=True)
    return False


def rouse(app: str) -> None:
    """The user has gone into a program they dictate into: it is asked now, so that the first words need not wait for it. A program
    that is just starting does not take the word yet."""
    for _ in range(5):
        if _around_caret(app) is not None or all([mac.wake(pid, again=True) for pid in _pids(app)]):
            return
        time.sleep(1)


def places(value: str, words: str) -> list[tuple[int, int]]:
    """Where these words stand in the text, as (start, end). As they are; if not found so, width, case and spaces may differ."""
    if not words:
        return []
    if found := [(m.start(), m.end()) for m in re.finditer(re.escape(words), value)]:
        return found
    plain = lambda t: [(c, n) for n, one in enumerate(t) if not one.isspace() for c in unicodedata.normalize("NFKC", one).casefold()]  # noqa: E731
    all_, want = plain(value), "".join(c for c, _ in plain(words))
    text = "".join(c for c, _ in all_)
    return [(all_[m.start()][1], all_[m.end() - 1][1] + 1) for m in re.finditer(re.escape(want), text)] if want else []


def caret_goal(value: str, after: str = "", before: str = "", to: str = "", nth: int = 0) -> int | str:
    """The place in the text that is meant, or in words why it cannot be told."""
    if to in ("start", "end"):
        return 0 if to == "start" else len(value)
    words = after or before
    if not words:
        return "没说放到哪几个字的后面或前面。"
    found = places(value, words)
    if not found:
        return f"框里没有“{words[:40]}”。照抄框里现在的字再来。"
    if len(found) > 1 and not nth:
        each = "；".join(f"第 {n} 处：…{value[max(0, a - 6):a]}【{value[a:b]}】{value[b:b + 6]}…".replace("\n", "⏎") for n, (a, b) in enumerate(found[:12], 1))
        return f"框里有 {len(found)} 处“{words[:40]}”，用 nth 说是第几处。{each}"
    if nth and not -len(found) <= nth <= len(found):
        return f"框里只有 {len(found)} 处“{words[:40]}”。"
    a, b = found[nth - 1 if nth > 0 else nth if nth < 0 else 0]
    return b if after else a


def too_many_words(said: str, words: str, after: bool) -> str:
    """ "牛奶后面" and the model names “牛奶 两盒”: what the user did say of it, if the rest was never said. Empty: nothing wrong."""
    if re.search(r"行|段|句|末尾|结尾|开头", said):
        return ""
    said, one = "".join(said.split()).casefold(), "".join(words.split()).casefold()
    if not one or one in said:
        return ""
    for n in range(len(one) - 1, 0, -1):
        part, rest = (one[:n], one[n:]) if after else (one[-n:], one[:-n])
        if part in said:
            return "" if any(rest[k:k + 2] in said for k in range(max(1, len(rest) - 1))) else part
    return ""


def move_caret(el: Any, value: str, goal: int) -> bool | int | None:
    """Put the caret there without the mouse. True: it stands there. A number: so many steps to the right (or left) are still to go,
    by the arrow keys. None: macOS does not say where it is."""
    want = (_units(value[:goal]), 0)
    if mac.span_of(el) != want:
        _select(el, *want)
        deadline = time.monotonic() + .3
        while mac.span_of(el) != want and time.monotonic() < deadline:
            time.sleep(.02)
    if (now := mac.span_of(el)) == want:
        scope.now().placed = (el, want, value)
        return True
    parts = _parts(value, now) if now is not None else None
    if parts is None:
        return None
    here = len(parts[0]) if goal <= len(parts[0]) else len(parts[0]) + len(parts[1])  # something marked: the first key takes it to that end
    return _steps(value[here:goal]) + bool(parts[1]) if goal >= here else -_steps(value[goal:here]) - bool(parts[1])


def caret_placed() -> Any:
    """The field in which Ariel has put the caret somewhere, while it still stands there and nothing was written since."""
    el, span, value = scope.now().placed or (None, None, None)
    try:
        return el if el is not None and mac.span_of(el) == span and mac.attr(el, "AXValue") == value else None
    except Exception:
        return None


# ---------------------------------------------------------------- writing

def note_typed(text: str, facts: dict[str, Any]) -> None:
    """Remember the field's content as Ariel's own, unless the user had already written in it."""
    state, before = scope.now(), facts.get("draft")
    if facts.get("focus") is None or not isinstance(before, str):
        state.own = None
    elif facts.get("replace") or not before.strip():
        state.own = (facts["focus"], text)
    else:
        state.own = (facts["focus"], before + text) if mac.is_own(facts) else None


def prepare_typing(facts: dict[str, Any]) -> None:
    """New text takes the place of the old in a search box. Where the caret has been put between two words, it stays."""
    el, placed = facts.get("focus"), caret_placed()
    scope.now().placed = None
    if placed is not None and placed == el and not facts.get("replace"):
        return
    value = mac.attr(el, "AXValue") if el is not None else None
    if not isinstance(value, str) or not value:
        facts["replace"] = False
    elif facts.get("search"):
        _select(el, 0, _units(value))


def field_text(facts: dict[str, Any]) -> str | None:
    """What stands in the checked field now; None when macOS cannot say."""
    value = mac.attr(facts["focus"], "AXValue") if facts.get("focus") is not None else None
    return value if isinstance(value, str) else None


def _all_selected(el: Any, value: str) -> bool:
    return mac.attr(el, "AXSelectedText") == value or mac.span_of(el) == (0, _units(value))


def all_selected(facts: dict[str, Any]) -> bool:
    return _all_selected(facts["focus"], str(facts.get("value") or ""))


def still_there(facts: dict[str, Any], selected: bool = False) -> bool:
    """Right before typing: the keyboard is still in the field that was checked, unchanged, and what is to be replaced is selected."""
    from ApplicationServices import AXUIElementCreateSystemWide
    if facts.get("focus") is None:
        return not selected
    el = mac.attr(AXUIElementCreateSystemWide(), "AXFocusedUIElement")
    if el is None or el != facts["focus"] or mac.attr(el, "AXValue") != facts.get("value"):
        return False
    if selected:
        return _all_selected(el, facts["value"])
    return bool(facts.get("search") or facts.get("over")) or not mac.attr(el, "AXSelectedText")


def marked(facts: dict[str, Any]) -> bool:
    return bool(facts.get("focus") is not None and mac.attr(facts["focus"], "AXSelectedText"))


def unmarked(facts: dict[str, Any]) -> bool:
    """After the delete key: has what was marked gone?"""
    deadline = time.monotonic() + .5
    while mac.attr(facts["focus"], "AXSelectedText"):
        if time.monotonic() >= deadline:
            return False
        time.sleep(.03)
    facts["value"] = field_text(facts)
    return True


def cleared(facts: dict[str, Any]) -> bool:
    """After "select all, delete": is the field empty? Only then is there room for the new text."""
    deadline = time.monotonic() + .5
    while (now := field_text(facts)) is not None and now.strip():
        if time.monotonic() >= deadline:
            return False
        time.sleep(.03)
    facts["value"] = now
    return True


def arrived(text: str, facts: dict[str, Any]) -> bool:
    """Is what was typed in the field? Once four new versions of a message never got there, and each time Ariel said it
    was written. True also where macOS cannot say."""
    want, before = mac.plain(text), mac.plain(str(facts.get("value") or ""))
    deadline = time.monotonic() + .7
    while (now := field_text(facts)) is not None and want:
        now = mac.plain(now)
        if want in now and (now != before or facts.get("search")):
            return True
        if time.monotonic() >= deadline:
            return now != before and _nearly(want, now)  # an app may put it in its own way ("..." as "…")
        time.sleep(.03)
    scope.now().unread = bool(want)
    return True


def unread() -> bool:
    """Could nobody read whether the last words arrived? Asked once."""
    state = scope.now()
    was, state.unread = state.unread, False
    return was


def in_search_box() -> bool:
    try:
        field = mac.read_view().field
        return field is not None and ("AXSearchField" in (mac.attr(field, "AXRole"), mac.attr(field, "AXSubrole")) or bool(mac.SEARCH.search(mac.text_of(field, ("AXTitle", "AXDescription", "AXPlaceholderValue")))))
    except Exception:
        return False


def typing_somewhere() -> bool:
    """Has any field the keyboard, whether or not macOS can read what is in it?"""
    try:
        return mac.read_view().field is not None
    except Exception:
        return False


def field_holds(text: str, whole: bool = False) -> bool | None:
    """Does the field with the keyboard hold this text, or (`whole`) nothing but this text: “同意” is in “不同意”, too. None where
    macOS cannot say: then nothing is sent by itself."""
    try:
        now = mac.read_view().draft
    except Exception:
        return None
    return None if now is None else _nearly(text, now) and (not whole or _nearly(now, text))


def field_at(x: float, y: float, frame: Any) -> bool:
    """Is the field with the keyboard the one at this place (0..1000)? True where macOS does not say where it is."""
    try:
        rect = mac.rect_of(mac.read_view().field)
        px, py = screens.point(x, y, frame)
    except Exception:
        return True
    return rect is None or rect[2] <= 0 or rect[0] - 60 <= px <= rect[0] + rect[2] + 60 and rect[1] - 40 <= py <= rect[1] + rect[3] + 40


def _focus_field(facts: dict[str, Any]) -> bool:
    """Put the keyboard into a text field without the mouse; only inside the app that is already in front."""
    from ApplicationServices import AXUIElementSetAttributeValue
    el = facts.get("element")
    if el is None or facts.get("role") not in mac.TEXT_ROLES - {"AXStaticText"} or facts.get("pid") != mac.front_pid():
        return False
    if AXUIElementSetAttributeValue(el, "AXFocused", True) != 0:
        return False
    deadline = time.monotonic() + .08
    while mac.attr(el, "AXFocused") is not True:
        if time.monotonic() >= deadline:
            return False
        time.sleep(.01)
    return True


def press_instead_of_click(cmd: Any, facts: dict[str, Any]) -> bool:
    """Press the approved control through Accessibility, leaving the user's pointer alone. False = use the mouse."""
    if cmd.verb != "click" or cmd.args.get("with"):
        return False
    if facts.get("role") in mac.TEXT_ROLES and "press" not in facts:
        el = facts.get("element")
        state = scope.now()
        state.search_box = el if mac.SEARCH.search(facts.get("named") or "") else None
        if state.covered:
            state.covered = False
            return False
        done = _focus_field(facts)
        if done:
            print("[PRESS] text field chosen without the mouse", flush=True)
        return done
    el = facts.get("press")
    if el is None:
        return False
    from ApplicationServices import AXUIElementPerformAction
    err = AXUIElementPerformAction(el, "AXPress")
    # Only "not supported" / "gone" prove nothing happened. Anything else (e.g. a timeout while a dialog opens)
    # may have worked, so never follow it with a second, real click.
    done = err not in (-25202, -25205, -25206)
    print(f"[PRESS] {facts.get('role')} {(facts.get('label') or '')[:30]!r} err={err} -> {'pressed without the mouse' if done else 'needs the mouse'}", flush=True)
    return done
