"""What macOS says: which window is in front, what is at a place, what stands in the field with the keyboard. And the pointer and the
few keys that are pressed from here. A picture shows neither the name of a button nor a thin line in a box.
"""
from __future__ import annotations

import os
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import scope, screens

MARK = 0x534B5944           # what is pressed from here carries this mark …
OURS = {MARK, 0x05C7_D1FE}  # … and what the app presses carries its own (MiniSkydiveTypes.swift): neither is the user's hand
OWN_APP = "io.github.ikarugaikoi.ariel"
SYSTEM_PROMPTS = {"com.apple.SecurityAgent", "com.apple.UserNotificationCenter", "com.apple.CoreServicesUIAgent", "com.apple.LocalAuthentication.UIAgent"}
_KINDS = {
    "delete": re.compile(r"删除|刪除|删掉|削除|清空|移除|去除|丢弃|捨てる|取り除く|废纸篓|ゴミ箱|\b(?:delete|remove|erase|trash|discard|clear all)\b", re.I),
    "leave": re.compile(r"卸载|アンインストール|退出|终止|終了|ログアウト|サインアウト|\b(?:uninstall|sign out|log ?out|quit)\b", re.I),
    "send": re.compile(r"发送|發送|傳送|送出|送信|发布|發佈|发表|投稿|公開する|提交|\b(?:send|post|publish|submit|unsubscribe)\b", re.I),
    "confirm": re.compile(r"确认|確認|确定|確定|允许|許可|同意|\b(?:confirm|allow|agree|accept)\b", re.I),
}
_MONEY = re.compile(r"支付|付款|购买|購入|下单|注文|转账|振込|送金|\b(?:pay|buy|purchase|order now|place order|checkout|transfer)\b", re.I)
SEARCH = re.compile(r"搜索|搜尋|検索|search|\bfind\b|网址|地址栏|アドレスバー|address (?:and|bar)|\burl\b|omnibox|查找", re.I)
_BUTTON_WORD = re.compile(r"按钮|按鈕|ボタン|\bbutton\b|键$", re.I)
TEXT_ROLES = {"AXTextArea", "AXTextField", "AXComboBox", "AXSearchField", "AXStaticText"}
_ONE_LINE = {"AXTextField", "AXComboBox", "AXSearchField"}
_BUTTONS = {"AXButton", "AXMenuItem", "AXMenuButton", "AXPopUpButton"}
PRESSABLE = _BUTTONS | {"AXLink", "AXCheckBox", "AXRadioButton", "AXDisclosureTriangle"}
MUTE = {None, "", "AXScrollArea", "AXWindow", "AXApplication", "AXUnknown", "AXWebArea", "AXGroup", "AXImage", "AXLayoutArea"}
NO_FIELDS = {"AXOutline", "AXList", "AXBrowser", "AXRow", "AXButton", "AXImage", "AXCheckBox", "AXRadioButton", "AXLink", "AXMenuItem", "AXMenu", "AXToolbar", "AXTabGroup", "AXPopUpButton", "AXSlider"}
SWITCHES = {"AXCheckBox", "AXSwitch", "AXRadioButton", "AXToggle"}
_ROLE_WORDS = {"AXButton": "按钮", "AXLink": "链接", "AXMenuItem": "菜单项", "AXMenuBarItem": "菜单", "AXCheckBox": "开关", "AXSwitch": "开关", "AXRadioButton": "选项", "AXPopUpButton": "下拉菜单", "AXTextField": "输入框",
          "AXTextArea": "输入框", "AXSearchField": "输入框", "AXSlider": "滑块", "AXStaticText": "文字", "AXImage": "图", "AXTab": "标签页", "AXHeading": "标题"}
CLICKS = {"click", "double_click", "right_click", "drag"}


# ---------------------------------------------------------------- one element, one app

def attr(el: Any, name: str) -> Any:
    from ApplicationServices import AXUIElementCopyAttributeValue
    err, val = AXUIElementCopyAttributeValue(el, name, None)
    return val if err == 0 else None


def text_of(el: Any, names: tuple[str, ...]) -> str:
    return " ".join(v.strip() for n in names if isinstance(v := attr(el, n), str) and v.strip())


def rect_of(el: Any) -> tuple[float, float, float, float] | None:
    from ApplicationServices import AXValueGetValue, kAXValueCGPointType, kAXValueCGSizeType
    pos, size = attr(el, "AXPosition"), attr(el, "AXSize")
    if pos is None or size is None:
        return None
    ok1, p = AXValueGetValue(pos, kAXValueCGPointType, None)
    ok2, s = AXValueGetValue(size, kAXValueCGSizeType, None)
    return (p.x, p.y, s.width, s.height) if ok1 and ok2 else None


def _can_press(el: Any) -> bool:
    from ApplicationServices import AXUIElementCopyActionNames
    err, names = AXUIElementCopyActionNames(el, None)
    return err == 0 and "AXPress" in (names or ()) and attr(el, "AXEnabled") is not False


def span_of(el: Any) -> tuple[int, int] | None:
    from ApplicationServices import AXValueGetValue, kAXValueCFRangeType
    raw = attr(el, "AXSelectedTextRange")
    ok, span = AXValueGetValue(raw, kAXValueCFRangeType, None) if raw is not None else (False, None)
    return tuple(span) if ok else None


def bundle(pid: int | None) -> str:
    from AppKit import NSRunningApplication
    running = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
    return str(running.bundleIdentifier() or "") if running else ""


def app_name(pid: int | None) -> str:
    from AppKit import NSRunningApplication
    running = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
    return str(running.localizedName() or "") if running else ""


def own_window(w: Any) -> bool:
    return int(w["kCGWindowOwnerPID"]) in (os.getpid(), os.getppid()) or w.get("kCGWindowOwnerName") in ("Ariel", "MiniSkydive")


def _owners_at(x: float, y: float) -> list[tuple[int, int]]:
    """(process, window layer) of the windows at a point, front to back, without Ariel's own."""
    import Quartz
    found: list[tuple[int, int]] = []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or []:
        b = w["kCGWindowBounds"]
        if own_window(w) or w.get("kCGWindowAlpha", 1) <= 0.01:
            continue
        if b["X"] <= x < b["X"] + b["Width"] and b["Y"] <= y < b["Y"] + b["Height"]:
            found.append((int(w["kCGWindowOwnerPID"]), int(w.get("kCGWindowLayer", 0))))
    return found


def front_pid() -> int | None:
    from ApplicationServices import AXUIElementCreateSystemWide, AXUIElementGetPid, AXUIElementSetMessagingTimeout
    sysw = AXUIElementCreateSystemWide()
    AXUIElementSetMessagingTimeout(sysw, 0.4)
    el = attr(sysw, "AXFocusedApplication")
    if el is not None:
        err, pid = AXUIElementGetPid(el, None)
        if err == 0:
            return int(pid)
    # Chrome gives no answer until it is woken. The window server knows; NSWorkspace, in a process without a run loop, goes on
    # naming an app that was closed long ago.
    return next(iter(_window_owners(on_screen=True)), None)


def _window_owners(on_screen: bool) -> list[int]:
    """The processes of ordinary windows, the frontmost first."""
    try:
        import Quartz
        kind = Quartz.kCGWindowListOptionOnScreenOnly if on_screen else Quartz.kCGWindowListOptionAll
        rows = Quartz.CGWindowListCopyWindowInfo(kind | Quartz.kCGWindowListExcludeDesktopElements, 0) or ()
    except Exception:
        return []
    found: list[int] = []
    for win in rows:
        size = win.get("kCGWindowBounds") or {}
        if win.get("kCGWindowLayer") == 0 and win.get("kCGWindowAlpha", 1) > .01 and size.get("Width", 0) > 80 and size.get("Height", 0) > 60 and not own_window(win):
            pid = int(win.get("kCGWindowOwnerPID") or 0)
            if pid and pid not in found:
                found.append(pid)
    return found


def running_apps() -> list[str]:
    """The apps with windows that are running, by the names the user sees. The model asked for “Messages” where the chats are in LINE."""
    try:
        from AppKit import NSApplicationActivationPolicyRegular, NSRunningApplication
        apps = (NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) for pid in _window_owners(on_screen=False))
        return [str(a.localizedName()) for a in apps if a is not None and a.activationPolicy() == NSApplicationActivationPolicyRegular and a.localizedName()][:40]
    except Exception:
        return []


def typing_goes_to_us() -> bool:
    """True while the keyboard belongs to Ariel's own box, so typed text would land there."""
    try:
        return bundle(front_pid()) == OWN_APP
    except Exception:
        return False


_CHROMIUM = re.compile(r"chrom|edgemac|brave|vivaldi|opera|thebrowser|thorium|whale|yandex", re.I)
_woken: dict[int, tuple[float, bool | None]] = {}  # when each was asked last, and whether it has taken the word (None: not known yet)


def _browser(pid: int) -> bool:
    """Built on Chromium itself, whatever its name: the ChatGPT app is. Electron brings the same helper in a framework of its own."""
    from AppKit import NSRunningApplication
    running = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    place = running.bundleURL() if running else None
    inside = Path(str(place.path()), "Contents/Frameworks").glob("*.framework/Versions/Current/Helpers/*crashpad_handler") if place else ()
    return bool(_CHROMIUM.search(bundle(pid) or "")) or any("Electron Framework" not in str(p) for p in inside)


def wake(pid: int, again: bool = False, every: bool = False) -> bool:
    """Electron and Chromium apps publish nothing of what is in their windows until asked, once. Electron knows one word for it,
    the browsers another: in Chrome no field was ever found, and nothing could be typed. `every`: with each word there is.
    False: it has not taken the word, or nobody knows yet."""
    if not pid or pid in _woken and not again:
        return bool(pid)
    now, (at, took) = time.monotonic(), _woken.get(pid, (float("-inf"), False))
    if not every and now - at < (1 if took is False else 3):
        return bool(took)  # it is at it: Chromium begins its two seconds anew with every request
    _woken[pid] = now, None
    from ApplicationServices import AXUIElementCreateApplication, AXUIElementSetAttributeValue, AXUIElementSetMessagingTimeout
    app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.6)
    asked = AXUIElementSetAttributeValue(app, "AXManualAccessibility", True) == 0
    if every or _browser(pid):
        asked = AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True) == 0 or asked
    _woken[pid] = now, asked
    if asked:
        time.sleep(0.5)
    return asked


def let_sleep(pid: int) -> None:
    """The word of the browsers did not help: taken back, since other programs move their windows differently with it."""
    if not _browser(pid):
        from ApplicationServices import AXUIElementCreateApplication, AXUIElementSetAttributeValue
        AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), "AXEnhancedUserInterface", False)


# ---------------------------------------------------------------- what is in front

@dataclass(frozen=True, repr=False)
class Snapshot:
    """Never written down: it holds what stands in the user's fields."""
    windows: tuple = ()  # (process, window, frame), front to back
    front: int | None = None
    title: str = ""
    recipient: str = ""
    field: Any = None
    draft: str | None = None

    def window(self) -> tuple[int, int] | None:
        """(process, window) in front."""
        return next(((pid, wid) for pid, wid, _ in self.windows if pid == self.front), None)


def snapshot(pid: int | None, *, background=False) -> Snapshot:
    if not pid:
        return Snapshot()
    try:
        wake(pid)
    except Exception:
        pass
    windows = []
    if not background:
        try:
            import Quartz
            for win in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0) or ():
                if own_window(win) or win.get("kCGWindowAlpha", 1) <= .01 or win.get("kCGWindowLayer") != 0:
                    continue
                rect = tuple(float(win["kCGWindowBounds"][k]) for k in ("X", "Y", "Width", "Height"))
                windows.append((int(win["kCGWindowOwnerPID"]), int(win["kCGWindowNumber"]), rect))
        except Exception:
            windows.clear()
    title = recipient = ""
    field = draft = None
    try:
        from ApplicationServices import AXUIElementCreateApplication, AXUIElementSetMessagingTimeout
        app = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(app, .12)
        win = attr(app, "AXFocusedWindow") or attr(app, "AXMainWindow")
        if win is not None:
            title = text_of(win, ("AXTitle",))
            selected = attr(win, "AXSelectedChildren") or ()
            if len(selected) == 1:
                recipient = text_of(selected[0], ("AXTitle", "AXDescription"))
        el = attr(app, "AXFocusedUIElement")
        if el is not None and attr(el, "AXRole") in TEXT_ROLES - {"AXStaticText"}:
            field = el
            if attr(el, "AXSubrole") != "AXSecureTextField":
                value = attr(el, "AXValue")
                if isinstance(value, str):
                    draft = value
    except Exception:
        pass  # no AX context on some applications, use the local image fallback
    return Snapshot(tuple(windows), pid, title, recipient, field, draft)


def read_view() -> Snapshot:
    try:
        front = front_pid()
        if front and bundle(front) == OWN_APP:
            front = None
    except Exception:
        front = None
    return snapshot(front)


def keypad() -> bool:
    """Is a calculator in front? Its keys are pressed, nothing is written there."""
    try:
        return bool(re.search(r"calc|soulver|numi\b|keypad", bundle(front_pid()) or "", re.I)) and read_view().draft is None
    except Exception:
        return False


def typing_nowhere() -> bool:
    from ApplicationServices import AXUIElementCreateApplication
    try:
        el = attr(AXUIElementCreateApplication(front_pid()), "AXFocusedUIElement")
        return el is None or attr(el, "AXRole") in MUTE
    except Exception:
        return False


# ---------------------------------------------------------------- what is at a place

def letters(value: str) -> str:
    """Spacing and punctuation may differ; 3.5, -2, 50% and every word may not."""
    value = re.sub(r"(?<=\d)\s*[.．]\s*(?=\d)", "点", value)
    value = re.sub(r"[-−－]\s*(?=\d)", "负", value)
    return re.sub(r"[^\w%％+＋/:：]+|_|(?<!\d)[:：/]|[:：/](?!\d)", "", value).lower()


def akin(name: str, what: str) -> bool:
    """Has the name something of what is meant? Two characters in a row say much in Chinese and nothing in Latin letters: "Click
    anywhere" had the "li" of "bilibili", and three times another tab was opened instead. There whole words count."""
    n, wanted = letters(name), letters(what)
    if not n or not wanted:
        return False
    if not re.fullmatch("[a-z0-9]+", n) and n in wanted or any(p in n for p in (wanted[i:i + 2] for i in range(len(wanted) - 1)) if not re.fullmatch("[a-z0-9]{2}", p)):
        return True
    ours, theirs = (re.findall("[a-z0-9]+", unicodedata.normalize("NFKC", v).lower()) for v in (what, name))
    return any(a == b or min(len(a), len(b)) > 3 and (a.startswith(b) or b.startswith(a)) for a in ours for b in theirs)


def short(label: str, most: int = 16) -> str:
    return label if len(label) <= most else label[:most - 1] + "…"


def risk(label: str, role: str | None = None) -> str | None:
    """What pressing something with this label could do. Long link or list texts are content, not commands."""
    label = label.strip()
    if not label:
        return None
    if role not in _BUTTONS and not _BUTTON_WORD.search(label) and len(label) > (8 if re.search(r"[\u3040-\u9fff]", label) else 20):
        return None
    if _MONEY.search(label):
        return "money"
    return next((k for k, rx in _KINDS.items() if rx.search(label)), None)


def control_at(pid: int, x: float, y: float) -> dict[str, Any]:
    """Role, readable label and (if any) pressable element at a point inside one app, even behind other windows."""
    from ApplicationServices import (
        AXUIElementCopyElementAtPosition, AXUIElementCreateApplication, AXUIElementSetMessagingTimeout,
    )
    facts: dict[str, Any] = {}
    labels: list[tuple[str, bool]] = []  # (text, found above the control itself)
    app_el = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app_el, 0.6)
    wake(pid)
    err, el = AXUIElementCopyElementAtPosition(app_el, x, y, None)
    if not err and el is not None:
        facts["element"] = el
    for depth in range(4):
        if err or el is None:
            break
        role = attr(el, "AXRole")
        facts.setdefault("role", role)
        if attr(el, "AXSubrole") == "AXSecureTextField":
            facts["secure"] = True
        if role in ("AXWindow", "AXWebArea", "AXApplication", "AXScrollArea"):
            break  # a page or window title does not name the thing under the pointer
        t = text_of(el, ("AXTitle", "AXDescription", "AXHelp"))
        if role == "AXStaticText":
            t = t or text_of(el, ("AXValue",))
        above = depth > 0 and ("press" in facts or role not in PRESSABLE)
        if role in PRESSABLE and "press" not in facts and _can_press(el):
            facts["press"], facts["role"] = el, role  # judge the control that would really be pressed
        if t:
            labels.append((t, above))
        if role in ("AXButton", "AXMenuItem", "AXLink"):
            break
        el = attr(el, "AXParent")
    label, inherited = next(((t, up) for t, up in labels if risk(t, facts.get("role"))), labels[0] if labels else ("", False))
    facts["label"], facts["inherited"] = label, inherited
    return facts


def top_at(x: float, y: float) -> dict[str, Any] | None:
    """What a person would say they are clicking there.

    Desk pets, the notification centre and the like lay see-through windows over the whole screen. Where such a floating
    window has neither a name nor anything to press, the control behind it counts. A system prompt is never looked through.
    """
    here = None
    for pid, layer in _owners_at(x, y)[:6]:
        seen = control_at(pid, x, y)
        seen["owner"], seen["pid"] = bundle(pid), pid
        here = here or seen
        if layer == 0 or seen["owner"] in SYSTEM_PROMPTS or (seen.get("label") and not seen.get("inherited")) or seen.get("press") is not None:
            return seen
    return here


def plain(value: str) -> str:
    """Apps add a line break or an invisible mark at the end; every other character counts, spaces too."""
    return re.sub(r"[\u200b\ufeff]", "", value).replace("\r\n", "\n").strip("\n")


def is_own(facts: dict[str, Any]) -> bool:
    """This very field holds exactly what Ariel left in it: nothing of the user's would be lost by replacing it."""
    own, draft = scope.now().own, facts.get("draft")
    return own is not None and isinstance(draft, str) and own[0] == facts.get("focus") and bool(draft.strip()) and plain(draft) == plain(own[1])


def _describe_field(el: Any, facts: dict[str, Any]) -> None:
    role = attr(el, "AXRole")
    facts["focus"], facts["focus_role"], facts["subrole"] = el, role, attr(el, "AXSubrole")
    facts["secure"] = facts["subrole"] == "AXSecureTextField"
    if not facts["secure"]:
        value, hint = attr(el, "AXValue"), attr(el, "AXPlaceholderValue")
        facts["draft"], facts["value"] = "" if isinstance(value, str) and value and value == hint else value, value
    facts["field"] = text_of(el, ("AXTitle", "AXDescription", "AXPlaceholderValue", "AXIdentifier"))
    names = text_of(el, ("AXTitle", "AXDescription"))
    if role in _ONE_LINE:  # a one-line box may also be recognised by its hint, its web name, or the model's name for it
        web = attr(el, "AXDOMClassList") or ()
        names = " ".join([facts["field"], text_of(el, ("AXDOMIdentifier",)), *(str(c) for c in web)]).replace("-", " ").replace("_", " ")
    facts["search"] = facts["subrole"] == "AXSearchField" or role in TEXT_ROLES and bool(SEARCH.search(names)) or role in _ONE_LINE and scope.now().search_box is not None and scope.now().search_box == el and (not facts.get("draft") or is_own(facts))
    # (only the model calls that one a search box: never at the cost of a draft)


def gather(verb: str, points: list[tuple[float, float]]) -> dict[str, Any]:
    from ApplicationServices import AXIsProcessTrusted
    if not AXIsProcessTrusted():  # without it labels read as empty, which would wave everything through
        raise PermissionError("no Accessibility permission")
    from ApplicationServices import AXUIElementCreateSystemWide, AXUIElementSetMessagingTimeout
    facts: dict[str, Any] = {}
    sysw = AXUIElementCreateSystemWide()
    AXUIElementSetMessagingTimeout(sysw, 0.4)
    facts["app"] = bundle(front_pid())
    if verb in ("type", "press", "hotkey"):
        if not facts["app"]:
            raise LookupError("front app unknown")
        el = attr(sysw, "AXFocusedUIElement")
        if el is not None:
            _describe_field(el, facts)
    for x, y in points:
        here = top_at(x, y)
        if here is None:
            break
        if not facts.get("label") or risk(here["label"], here.get("role")):
            facts["label"], facts["inherited"] = here["label"], here["inherited"]
        for k in ("role", "press", "element", "owner", "pid", "secure"):
            if k in here:
                facts.setdefault(k, here[k])
    facts.setdefault("label", "")
    if verb in CLICKS:
        facts["place"] = place(facts.get("element"), facts.get("pid"))
    return facts


def steady(title: str) -> str:
    """Without the number of what is unread: "受信トレイ (3)" becomes "(4)" by itself. "第 3 章" and "第 4 章" are two places."""
    return re.sub(r"[(（\[【]\s*\d[\d,.]*\+?\s*[)）\]】]", "", title)


def place(el: Any = None, pid: int | None = None) -> str:
    """Which page, which chat, which app: "Safari" alone says nothing about where the words would go. Of a control, its own window: it
    may stand beside the one in front."""
    front = front_pid()
    view, window = snapshot(pid or front, background=True), attr(el, "AXWindow") if el is not None else None
    title = text_of(window, ("AXTitle",)) if window is not None else view.title
    return f"{title} {view.recipient if title == view.title else ''} {app_name(pid or front)}"


def line_of(facts: dict[str, Any]) -> str:
    """The words in the row of a small control: four rows have a button called “削除”."""
    if "line" in facts:
        return facts["line"]
    el = facts.get("press") or facts.get("element")
    if el is None or facts.get("role") not in PRESSABLE:
        return ""
    try:
        up, own = el, (facts.get("activates") or facts.get("label") or "").strip()
        for _ in range(4):
            up = attr(up, "AXParent")
            if up is None or attr(up, "AXRole") in ("AXWindow", "AXApplication", "AXWebArea", "AXToolbar", "AXMenu"):
                return ""
            rect = rect_of(up)
            if rect is None or rect[3] > 130:  # no row any more
                return ""
            words, level = [], [up]
            for _ in range(3):
                level = [c for e in level for c in list(attr(e, "AXChildren") or ())[:20]][:60]
                for part in level:
                    if attr(part, "AXRole") in ("AXStaticText", "AXTextField", "AXTextArea", "AXHeading", "AXLink"):
                        text = str(attr(part, "AXValue") or attr(part, "AXTitle") or "").strip()
                        if text and text != own and text not in words:
                            words.append(text)
            if words:
                return " ".join(words)[:70]
    except Exception:
        pass
    return ""


def there(facts: dict[str, Any]) -> str:
    """What macOS says is at the place: “按钮“削除”（这一行：家賃を振り込む）”."""
    label = (facts.get("label") or "").strip()
    half = label[:len(label) // 2]
    label = short(half if half and label == f"{half} {half}" else label, 60)
    kind, line = _ROLE_WORDS.get(facts.get("role") or "", ""), line_of(facts)
    if facts.get("role") in TEXT_ROLES and not facts.get("secure") and facts.get("element") is not None:  # a file in a list is a field called “list view”
        value = attr(facts["element"], "AXValue")
        if isinstance(value, str) and 0 < len(value.strip()) <= 60 and letters(value) != letters(label):
            label, kind = short(value.strip(), 60), "文字"
    return (f"{kind}“{label}”" if label else kind or "没有名字的地方") + (f"（这一行：{line}）" if line and letters(line) != letters(label) else "")


def switched(el: Any) -> bool | None:
    value = attr(el, "AXValue")
    return None if value is None else str(value).strip() not in ("0", "False", "false", "")


def _box_of(button: Any) -> Any:
    """The text box a send button belongs to: the only one in the smallest group around it. None when there are several."""
    group, left = button, 160  # elements to look at, at most
    for _ in range(7):
        group = attr(group, "AXParent")
        if group is None or attr(group, "AXRole") == "AXApplication":
            return None
        boxes, queue = [], [(group, 0)]
        while queue and left > 0:
            el, depth = queue.pop(0)
            left -= 1
            if attr(el, "AXRole") in ("AXTextArea", "AXTextField", "AXComboBox"):
                boxes.append(el)
            elif depth < 5:
                queue += [(c, depth + 1) for c in list(attr(el, "AXChildren") or ())[:20]]
        if queue:
            return None  # too big to be sure
        if boxes:
            return boxes[0] if len(boxes) == 1 else None
    return None


def holds(el: Any, point: tuple[float, float]) -> bool:
    """Does the field cover that place, or the frame drawn around it?"""
    box = rect_of(el)
    return box is not None and box[0] - 24 <= point[0] <= box[0] + box[2] + 24 and box[1] - 16 <= point[1] <= box[1] + box[3] + 16


def in_field(here: dict[str, Any], point: tuple[float, float]) -> bool:
    """Is this place in a text box? The words in a box are a text of their own to macOS, and a chat box has no name, only that of
    the group around it. The list of messages above has such a name too: every click between two words of the box was sent
    up there, twenty times."""
    if here.get("role") not in MUTE | {"AXStaticText"}:
        return False
    el = here.get("element")
    try:
        up = el
        for _ in range(6):
            if up is None or (role := attr(up, "AXRole")) in ("AXWindow", "AXApplication", "AXWebArea"):
                break
            if role in TEXT_ROLES - {"AXStaticText"}:
                return True
            up = attr(up, "AXParent")
        box = _box_of(el) if el is not None and here.get("inherited") else None  # the space between the box and its frame
        return box is not None and holds(box, point)
    except Exception:
        return False


def aimed(x: float, y: float, frame: Any, what: str) -> tuple[int, bool, bool]:
    """How well what macOS knows at this place of the picture (0..1000) fits what the model means to click:
    (points, no doubt, macOS knows nothing there)."""
    try:
        point = screens.point(x, y, frame)
        here = top_at(*point) or {}
    except Exception:
        return 0, False, True
    field = here.get("role") in TEXT_ROLES - {"AXStaticText"} or in_field(here, point)
    control = field or here.get("role") in PRESSABLE | {"AXMenuItem", "AXMenuBarItem", "AXPopUpButton", "AXSwitch", "AXSlider"}
    label, line = "" if here.get("inherited") else here.get("label") or "", line_of(here)
    # Words around a control are not the control: a dialog says “削除 編集 閉じる” everywhere between its buttons.
    called = akin(label, what) and (control or len(label) <= 2 * len(what) + 4) or field and bool(re.search(r"框|栏|欄|入力|input|box|field", what, re.I))
    in_line = control and akin(line, what)
    return 2 * called + in_line + control, control and called and (in_line or not line), not control and (len(here.get("label") or "") > 60 or not here.get("label") and here.get("role") in MUTE)


def turned_into(x: float, y: float, frame: Any, was: str, what: str) -> str:
    """The control at this place (0..1000), if it goes by another name than when it was clicked a moment ago, and not by the one the
    model means: “播放” has become “暂停”, so that click did work, and one more would take it back. Else empty."""
    try:
        here = top_at(*screens.point(x, y, frame)) or {}
    except Exception:
        return ""
    now, old = "" if here.get("inherited") else (here.get("label") or "").strip(), (re.search(r"“([^”]*)”", was) or ("", ""))[1]
    if now == f"{now[:len(now) // 2]} {now[:len(now) // 2]}":  # title and description are the same
        now = now[:len(now) // 2]
    if here.get("role") not in PRESSABLE or not now or not old or len(now) > 30 or letters(now)[:30] == letters(old)[:30] or letters(now) in letters(what):
        return ""
    return now


# ---------------------------------------------------------------- the pointer and the keys

def _last(*kinds: int) -> float:
    try:
        import Quartz
        return time.time() - min(Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateHIDSystemState, k) for k in kinds)
    except Exception:
        return 0.0


_CLICKS = (1, 3, 25, 29, 31)  # left, right and other button down, and two swipes


def clicked_at() -> float:
    """When the last mouse button was pressed on this Mac (0 = unknown)."""
    return _last(*_CLICKS)


def user_acted_at() -> float:
    """When the last mouse button or key was pressed on this Mac (0 = unknown). Only the time; not what, and not where."""
    return _last(*_CLICKS, 10)


def mouse_busy(quiet_s: float) -> bool:
    import Quartz
    hid = Quartz.kCGEventSourceStateHIDSystemState
    if any(Quartz.CGEventSourceButtonState(hid, b) for b in (Quartz.kCGMouseButtonLeft, Quartz.kCGMouseButtonRight)):
        return True
    kinds = (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDragged, Quartz.kCGEventScrollWheel)
    return min(Quartz.CGEventSourceSecondsSinceLastEventType(hid, k) for k in kinds) < quiet_s


def turning(quiet_s: float) -> bool:
    """A button is held or the page is being scrolled."""
    import Quartz
    hid = Quartz.kCGEventSourceStateHIDSystemState
    return any(Quartz.CGEventSourceButtonState(hid, b) for b in (Quartz.kCGMouseButtonLeft, Quartz.kCGMouseButtonRight)) or Quartz.CGEventSourceSecondsSinceLastEventType(hid, Quartz.kCGEventScrollWheel) < quiet_s


def pointer_position() -> tuple[float, float]:
    import Quartz
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return (p.x, p.y)


def return_pointer(pos: tuple[float, float]) -> None:
    """Give the user's pointer back where it was."""
    import Quartz
    Quartz.CGWarpMouseCursorPosition(pos)
    Quartz.CGAssociateMouseAndMouseCursorPosition(True)


def click_with(point: tuple[float, float], key: str) -> None:
    """A click with a key held down: ⌘ to mark one more, ⇧ to mark a whole row of them. The app itself has no such click."""
    import Quartz
    flag = {"cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift}[key]
    for kind, pause in ((Quartz.kCGEventMouseMoved, 0.015), (Quartz.kCGEventLeftMouseDown, 0.03), (Quartz.kCGEventLeftMouseUp, 0.03)):
        ev = Quartz.CGEventCreateMouseEvent(None, kind, point, Quartz.kCGMouseButtonLeft)
        Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGEventSourceUserData, MARK)
        Quartz.CGEventSetFlags(ev, flag)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        time.sleep(pause)
    let_go()


def tap_modifier(keys: list[str]) -> None:
    """⌃ alone, pressed and let go ("连点两下 Ctrl 键"): neither hand had a way to do that."""
    import Quartz
    code = {"cmd": 55, "shift": 56, "alt": 58, "ctrl": 59}
    flag = {"cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift, "alt": Quartz.kCGEventFlagMaskAlternate, "ctrl": Quartz.kCGEventFlagMaskControl}
    held = 0
    for down, row in ((True, keys), (False, keys[::-1])):
        for k in row:
            held = held | flag[k] if down else held & ~flag[k]
            ev = Quartz.CGEventCreateKeyboardEvent(None, code[k], down)
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGEventSourceUserData, MARK)
            Quartz.CGEventSetFlags(ev, held)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
            time.sleep(0.03)


def only_modifiers(cmd: Any) -> list[str]:
    known = {"command": "cmd", "control": "ctrl", "option": "alt", "opt": "alt"}
    keys = [known.get(str(k).lower(), str(k).lower()) for k in cmd.args.get("keys", [])] if cmd.verb in ("press", "hotkey") else []
    return keys if keys and all(k in ("cmd", "ctrl", "alt", "shift") for k in keys) else []


def let_go() -> None:
    """No key is held down any more. macOS keeps the ⌘ of a made-up shortcut in mind, and what comes next takes it over: "select
    all, delete" in the name of a file became ⌘⌫ and the file was in the bin; the click after a ⌘-click marked one more."""
    import Quartz
    ev = Quartz.CGEventCreateKeyboardEvent(None, 55, False)  # ⌘ goes up
    Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGEventSourceUserData, MARK)
    Quartz.CGEventSetFlags(ev, 0)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
