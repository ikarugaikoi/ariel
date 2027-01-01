"""What Ariel may not do, or not without a yes: the black list.

The model decides by itself. What can be taken back needs no question, and what the user has asked for is no surprise. Money,
deleting for good, passwords, shutting down, and words that go out to somebody although nobody said so: those are looked at here,
by what macOS says about the place, whatever the model says about it.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from ..endpoint import FORBIDS, normalized
from ..intent import answer, ordered
from ..sending import NOT_AFTER, NOT_ITS_WORDS, NOT_SO, SAYS_NOT, surely
from . import fields, mac, scope, screens

TERMINALS = {
    "com.apple.Terminal", "com.googlecode.iterm2", "dev.warp.Warp-Stable", "com.mitchellh.ghostty",
    "net.kovidgoyal.kitty", "org.alacritty", "com.microsoft.VSCode", "com.apple.ScriptEditor2", "com.apple.dt.Xcode",
}
_WIPE = re.compile(r"清倒废纸篓|清空废纸篓|倒数?废纸篓|永久删除|彻底删除|立即删除|ゴミ箱を空に|完全に(?:削除|消去)|すぐに削除|empty (?:trash|bin)|delete (?:permanently|immediately|forever)|erase (?:disk|all)|抹掉|フォーマット|format disk", re.I)
_ENTER_TOO = ({"ctrl", "m"}, {"ctrl", "j"})
_DELETES = re.compile(r"删除|刪除|删掉|削除|\b(?:delete|remove account|discard)\b", re.I)
_ENDS = re.compile(r"关机|关闭电脑|重新?启动|退出登录|注销|卸载|システム終了|再起動|ログアウト|サインアウト|アンインストール|\b(?:shut ?down|restart|reboot|log ?out|sign out|uninstall)\b", re.I)
_BUYS = re.compile(r"支付(?!宝)|付款|购买|購入|下单|提交订单|注文を?確定|注文する|转账|振込|送金|打赏|充值|チャージ|\b(?:pay(?: now)?|buy(?: now)?|purchase|place (?:your )?order|transfer|subscribe (?:now|for|and))\b", re.I)
_BUYS_BY_LINK = re.compile(r"(?:确认|立即|马上)(?:支付|付款|购买)|提交订单|(?:注文|購入|支払い?)を?確定|\b(?:pay now|buy now|place (?:your )?order)\b", re.I)  # other links only lead to a page
_OPENS_EDITOR = re.compile(r"^(?:返信(?:する)?|回复|回覆|reply|reply all|全員に返信)$", re.I)
_SENDS_OUT = re.compile(r"发送|發送|傳送|送出|送信|发布|發佈|发表|投稿|公開する|返信する|\b(?:send|post|publish|reply|tweet)\b", re.I)
_GIVES_BACK = {"com.apple.finder", "com.apple.iCal", "com.apple.Notes", "com.apple.reminders", "com.apple.mail", "com.apple.Photos"}  # ⌘Z or a bin of their own
_BASKET = re.compile(r"购物车|購物車|カート|买い物かご|買い物かご|\b(?:cart|basket)\b", re.I)  # out of the basket is no loss
_PEOPLE = re.compile(r"line\b|naver|telegram|discord|whatsapp|mobilesms|messages|mail|outlook|slack|teams|wechat|xinwechat|qq|skype|messenger|signal|instagram|zoom", re.I)
_PEOPLE_PAGE = re.compile(r"gmail|outlook|メール|邮箱|邮件|twitter|\bX\b|微博|weibo|小红书|instagram|facebook|messenger|whatsapp|telegram|discord|slack|line|bilibili|哔哩|知乎|reddit|youtube|贴吧", re.I)
_WIPES_BY_COMMAND = re.compile(r"\bsudo\b|\brm\s|\bmkfs|\bdd\s+if=|\bdiskutil\s+(?:erase|partition)|\bshutdown\b|\breboot\b|\bgit\s+(?:push\s+.*(?:--force|-f\b)|reset\s+--hard|clean\s+-)|curl[^|]*\|\s*(?:ba|z)?sh|:\(\)\s*\{", re.I)
_ORDERS_IT = {
    "send": re.compile(r"发(?!现|生|烧|热|布会|票|型|言|展|呆|明|音|动|挥|亮)|送信|送出|送って|返信|返事|伝えて|回复|回(?!来|去|到|家|头|车|收|忆|顾|放|退|滚|档|形|合|答|复|信|弹|拨)|问(?:一?下|问)?(?!题|候|号|卷|世|我|你|一|过)[^\s,，。]|告诉(?!我)|转告|通知(?!栏|中心|我)|(?:跟|和|给|对)(?!\s*我)\s*\S{1,10}?\s*说|说一声|投稿|\b(?:send|post|reply)\b", re.I),
    "delete": re.compile(r"删|清空|清掉|去掉|扔|丢掉|移除|取消|撤掉|不要了|消して|消す|削除|キャンセル|\b(?:delete|remove)\b", re.I),
    "leave": re.compile(r"关机|关电脑|重启|重新启动|退出登录|注销|登出|卸载|\b(?:shut ?down|restart|reboot|log ?out|uninstall)\b", re.I),
}


@dataclass(frozen=True)
class Held:
    """A step that only the user can allow: a yes covers this kind in this app until the whole request is done."""
    kind: str
    app: str
    question: str = field(compare=False)
    label: str = ""
    place: str = ""
    button: Any = field(default=None, repr=False)  # the payment button that Enter or Space would press

    row: str = field(default="", compare=False, repr=False)  # of a payment: as it stood there when the user was asked, and when that was
    element: Any = field(default=None, compare=False, repr=False)
    at: float = field(default_factory=time.monotonic, compare=False, repr=False)

    @property
    def about(self) -> str:
        """What a yes is about. Of a command its name, too: "关了吧" is one only where something is to be closed."""
        return f"command:{self.app}" if self.kind == "command" else self.kind

    def covers(self, other: "Held") -> bool:
        """Said yes to the one, may the other go, in the same request? Another button on the same page, or the same button on the
        next (a dialog asks once more), yes; what costs money, only at the same price and on the same page."""
        if self.kind != other.kind or self.app != other.app or self.button != other.button:
            return False
        mine, its = (re.findall(r"\d+", h.label) for h in (self, other))
        if self.kind == "money" and mine and its and mine != its:  # 100 became 200 on the same page
            return False
        if self.place and self.place == other.place:
            return True
        return self.label == other.label and (self.kind != "money" or not self.place or not other.place)


_ASKS = re.compile(r"[?？吗]\s*$|了没有?$|是不是|有没有|什么时候|为什么|怎么")


def _counted_down(old: str, new: str, seconds: float) -> bool:
    """The same row, but every clock in it that differs ("残り 09:58") went down by about these seconds."""
    clock = r"(?<![\d:])(\d{1,2}):([0-5]\d)(?![\d:])"
    (a, was), (b, now) = ((re.sub(clock, "", r), [int(m) * 60 + int(s) for m, s in re.findall(clock, r)]) for r in (old, new))
    return a == b and was != now and all(x == y or 0 < x - y and abs(x - y - seconds) <= 4 for x, y in zip(was, now))


def _payment_row(facts: dict[str, Any], asked: Held | None) -> str:
    """The row of the button that costs money; the one that was asked about, if nothing but a timer has run on in it."""
    def clean(line: str) -> str:
        return re.sub(r"\d+(?::\d+){2,}", "", line)
    row = clean(facts["payment_row"])
    if asked is not None and facts.get("element") == asked.element and _counted_down(asked.row, row, time.monotonic() - asked.at):
        time.sleep(1.2)  # a timer goes on by itself; the 19:30 that has become the 19:18 is another train
        now = clean(mac.line_of(facts))
        return asked.row if _counted_down(row, now, 1.2) else now
    return row


def orders(said: str) -> set[str]:
    """What the user has told Ariel to do, clause by clause; the last word on a thing counts: "先别发，改完再发" is an order,
    "发给他，算了，别发" is none. "告诉我他写了什么" and "他回了吗" order nothing."""
    out: dict[str, bool] = {}
    said = NOT_ITS_WORDS.sub("", said)
    said = re.sub(r"等(?:我|会儿?|一下|一等|一会儿?)[^，,。]{0,14}?(?:再|后|之后)[^，,。]{0,4}?(?:发送?|删|关|回)", "", said)  # "等我确认后再发": not yet
    negative = False
    for clause in re.split(r"[，,。.；;！!\n]|然后|接着|(?<!不要)(?<!别)(?<!不用)(?<!不能)再(?=发|删|关|回)|but|then", said):
        if not (clause := clause.strip()):
            continue
        if FORBIDS.fullmatch(normalized(clause)):  # 不 and 不用 are an answer, and what comes after them is a new order
            negative = True
            continue
        for kind, rx in _ORDERS_IT.items():
            if m := rx.search(clause):
                before = clause[max(0, m.start() - 12):m.end()]
                asked = bool(_ASKS.search(clause)) and not (kind == "send" and re.search(r"问|告诉|说", clause))  # "问他删了没有" is to be sent
                if not asked:
                    out[kind] = not (negative or NOT_SO.search(before) or SAYS_NOT.search(clause[:m.start()]) or NOT_AFTER.match(clause, m.end()))
        negative = False
    return {k for k, yes in out.items() if yes}


fence = ""  # a test on the real Mac may touch this app only
IN_A_TEST = "现在是测试，只能在测试窗口里操作"


def begin(said: str) -> None:
    """A new request."""
    scope.now().begin(said, surely(said) is True)


def allow_sending() -> None:
    """The user has said so, or yes to Ariel's own question whether to send."""
    scope.now().may_send = True


def doubt_voice(on: bool) -> None:
    """Nobody knows whether the user said these words."""
    scope.now().unsure = on


def voice_doubted() -> bool:
    return scope.now().unsure


def agrees(kind: str, said: str) -> bool:
    """ "可以，买吧": a yes, or the very thing that was asked about, and nothing more. "买那个包" is something new."""
    return answer(kind, said) is True


def grant(held: Held) -> None:
    """The user has said yes to it: it covers this kind until the request is done, and the very next step has to be this one."""
    state = scope.now()
    state.agreed.append(held)
    state.expects = held


def no_longer_expected() -> None:
    """It could not be done as it was; the model looks for it again."""
    scope.now().expects = None


def spent_yes() -> None:
    """The step that a yes was for goes out. Whether it worked is another matter: nothing is paid twice on one yes."""
    state = scope.now()
    state.expects = None
    used, state.spending = state.spending, None
    if used is not None and used in state.agreed:
        state.agreed.remove(used)


def held() -> Held | None:
    state = scope.now()
    held, state.held = state.held, None
    return held


def hit() -> tuple[str, Any]:
    """What the last click fell on, once."""
    state = scope.now()
    found, state.hit = state.hit, ("", None)
    return found


def mute() -> bool:
    """Did the last click fall on a place of which macOS knows nothing?"""
    return bool(scope.now().mute)


def may_send() -> bool:
    return scope.now().may_send


UNKNOWN_VOICE = "not known to be the user's voice"


def sends_unasked(verb: str, args: dict[str, Any], facts: dict[str, Any]) -> bool:
    """Would this send something, in answer to a sound that may not have been the user, without a word about sending? "对。" was
    a noise; Claude's question was on the screen, and the model sent it as the answer. Telling the model does not help."""
    state = scope.now()
    if not state.unsure:
        return False
    said = state.request
    if "send" in orders(said) | ordered(said) or re.search(r"[让叫]\s*(?:他|她|它|[A-Za-z]+)", said):
        return False
    if verb in mac.CLICKS:
        return facts.get("role") in mac.PRESSABLE and len(facts.get("label") or "") <= 60 and bool(_SENDS_OUT.search(facts.get("label") or ""))
    keys = _keys(args.get("keys", [])) if verb in ("press", "hotkey") else set()
    if not (keys & {"enter", "space"} or keys in _ENTER_TOO):
        return False
    if _SENDS_OUT.search(facts.get("activates") or ""):
        return True
    chat = facts.get("focus_role") == "AXTextArea" or facts.get("focus_role") in mac.TEXT_ROLES and _people(facts)
    return chat and keys != {"space"} and "shift" not in keys and not fields.in_search_box()


NOT_TOLD = "the user has not said that it is to be sent"
WEB_SEND = NOT_TOLD + " (web form or chat)"
_AI_CHAT = re.compile(r"claude|ikarugaikoi\.companion|anthropic|chatgpt|openai|codex|gemini|copilot|deepseek|perplexity|qwen|千问|豆包|doubao|kimi|元宝|lmstudio", re.I)
_SEND_BUTTON = re.compile(r"((?:メッセージを)?送信(?:する)?|发送(?:消息)?|發送|傳送|send(?: message)?)(?:\s+\1)?(?:\s*[(（].*[）)])?", re.I)
_NOT_THE_BUTTON = re.compile(r"済|履歴|設定|オプション|予約|取り?消|キャンセル|撤回|定时|选项|\b(?:sent|options|settings|undo|cancel)\b", re.I)


def sends(verb: str, args: dict[str, Any], facts: dict[str, Any]) -> bool:
    """Would words go out to somebody by this, a person or an AI?"""
    app, place = facts.get("owner") or facts.get("app") or "", facts.get("place") or ""
    web = bool(re.search(r"safari|chrom|firefox|edge|arc|thorium|browser|brave", app, re.I))
    if not (_people(facts) or _AI_CHAT.search(place if web else app)):
        # A page title need not name the chat. A form may use the very same button.
        if not web or facts.get("search") or facts.get("secure"):
            return False
        label = facts.get("label") if verb in mac.CLICKS and facts.get("role") in mac.PRESSABLE else facts.get("activates")
        facts["web_send"] = bool(_SEND_BUTTON.fullmatch((label or "").strip()))
        return facts["web_send"]
    if verb in mac.CLICKS:
        label = (facts.get("label") or "").strip()
        return facts.get("role") in mac.PRESSABLE and len(label) <= 60 and bool(_SENDS_OUT.search(label)) and not _NOT_THE_BUTTON.search(label) \
            and not (_OPENS_EDITOR.match(label) and facts.get("nothing_written"))
    keys = _keys(args.get("keys", [])) if verb in ("press", "hotkey") else set()
    if keys == {"cmd", "shift", "d"}:
        return app == "com.apple.mail"
    if not (keys & {"enter", "space"} or keys in _ENTER_TOO):
        return False
    if facts.get("activates"):
        return bool(_SENDS_OUT.search(facts["activates"])) and not _NOT_THE_BUTTON.search(facts["activates"])
    if keys == {"space"} or "shift" in keys or facts.get("focus_role") not in mac.TEXT_ROLES or not str(facts.get("draft") or "").strip():
        return False
    by_mail = bool(_ENTER_IS_A_LINE.search(f"{app} {place}"))
    return facts.get("focus_role") == "AXTextArea" and ("cmd" in keys or not by_mail) and not fields.in_search_box()


def enter_sends() -> bool:
    """Would enter, pressed now in the field with the keyboard, send what stands there?"""
    try:
        facts = mac.gather("press", [])
        facts["place"] = facts.get("place") or mac.place()
        return sends("press", {"keys": ["enter"]}, {**facts, "draft": facts.get("draft") or "x"})
    except Exception:
        return False  # the press itself is looked at again


def would_send_unasked() -> bool:
    """The same before anything is written: enter, where the keyboard is now."""
    if not scope.now().unsure:
        return False
    try:
        return sends_unasked("press", {"keys": ["enter"]}, mac.gather("press", []))
    except Exception:
        return True


def _people(facts: dict[str, Any]) -> bool:
    """Would it reach a person? A chat with Claude, Codex or ChatGPT does not."""
    app = facts.get("owner") or facts.get("app") or ""
    if _PEOPLE.search(app.rsplit(".", 1)[-1]) or _PEOPLE.search(app):
        return True
    return bool(re.search(r"safari|chrom|firefox|edge|arc|thorium|browser|brave", app, re.I) and _PEOPLE_PAGE.search(facts.get("place") or "") and not re.search(r"claude|chatgpt|gemini|codex", facts.get("place") or "", re.I))


_SHELLS = {"com.apple.Terminal", "com.googlecode.iterm2", "dev.warp.Warp-Stable", "com.mitchellh.ghostty", "net.kovidgoyal.kitty", "org.alacritty"}
_PROMPT = re.compile(r"^[^\n]{0,120}?[%$#>❯➜]\s", re.M)
_ENTER_IS_A_LINE = re.compile(r"\.mail\b|outlook|gmail|メール|邮箱|邮件", re.I)  # there Enter is a new line


def _in_shell(facts: dict[str, Any]) -> bool:
    app = facts.get("app") or ""
    return app in _SHELLS or app in TERMINALS and bool(re.search(r"terminal|ターミナル|终端", f"{facts.get('field') or ''}", re.I))


def _pending(facts: dict[str, Any]) -> str:
    """The command that waits for Enter: what stands behind the last prompt, and what Ariel has typed. An "rm" further up was run long ago."""
    shown = str(facts.get("draft") or "")[-6000:].rstrip("\n")
    last = None
    for last in _PROMPT.finditer(shown):
        pass
    return f"{facts.get('typed') or ''}\n{shown[last.end():] if last else shown[-400:]}"


def danger(verb: str, args: dict[str, Any], facts: dict[str, Any], said: str) -> tuple[str, str] | str | None:
    """The black list. (kind, question): the user has to say yes. str: never, whoever asks. None: go ahead.

    What can be taken back needs no question, and what the user has asked for is no surprise: "全删了重打，然后发出去" is one
    order for the whole of it. Buying and deleting for good are asked about even so, once."""
    app, label = facts.get("app") or "", (facts.get("label") or "").strip()
    owner = facts.get("owner") or app
    if owner in mac.SYSTEM_PROMPTS or app in mac.SYSTEM_PROMPTS and verb in ("type", "press", "hotkey"):
        return "这是系统的密码或授权窗口，只能用户自己来"
    if verb == "type" and facts.get("secure"):
        return "这是密码框，只能用户自己输入"
    if verb == "open_url":
        return None if re.match(r"(?:https?://)?[^\s:]+(?::\d+)?(?:/|$|\?)", str(args.get("text", ""))) else "只能打开普通网址"
    ordered_ = orders(said)
    if verb == "type":
        if _in_shell(facts) and "\n" in str(args.get("text") or "").strip() and _WIPES_BY_COMMAND.search(str(args["text"])):
            return "wipe", "终端里这几条命令可能会删东西或改系统。要执行吗？"
        return None
    if verb == "right_click":  # it only opens a menu
        return None
    if verb in mac.CLICKS:
        return _pressing(label, facts.get("role"), facts, ordered_)
    if verb not in ("press", "hotkey"):
        return None
    keys = _keys(args.get("keys", []))
    held = keys & {"cmd", "ctrl"}
    if facts.get("secure") and (keys >= {"cmd", "v"} or not held and any(len(k) == 1 or k == "space" for k in keys)):
        return "这是密码框，只能用户自己输入"
    if "delete" in keys and "cmd" in keys and app == "com.apple.finder" and keys & {"shift", "alt"}:
        return "wipe", "这会把东西永久删掉，找不回来。可以吗？"
    if keys >= {"cmd", "shift", "q"}:
        return "leave", "这会退出登录。可以吗？"
    enter = "enter" in keys or keys in _ENTER_TOO
    if enter and _in_shell(facts):
        if _WIPES_BY_COMMAND.search(_pending(facts)):
            return "wipe", "终端里这条命令可能会删东西或改系统。要执行吗？"
        if facts.get("draft") is None and not facts.get("typed"):
            return "wipe", "我看不到终端里写着什么。要按回车执行吗？"
        return None
    if "send" not in ordered_ and _people(facts):
        written = facts.get("focus_role") == "AXTextArea" and bool((facts.get("draft") or "").strip())
        by_mail = bool(_ENTER_IS_A_LINE.search(f"{app} {facts.get('place') or ''}"))
        if keys == {"cmd", "shift", "d"} and app == "com.apple.mail" and facts.get("focus_role") in mac.TEXT_ROLES or written and enter and "shift" not in keys and ("cmd" in keys or not by_mail):
            return "send", "字写好了。现在发出去吗？"
    if (enter or keys == {"space"}) and not held and facts.get("activates"):  # the button that has the keyboard, or the default one of the dialog
        return _pressing(facts["activates"].strip(), "AXButton", facts, ordered_)
    return None


def _keys(keys: Any) -> set[str]:
    same = {"command": "cmd", "meta": "cmd", "super": "cmd", "control": "ctrl", "opt": "alt", "option": "alt", "return": "enter", "kp_enter": "enter", "numpad_enter": "enter", "backspace": "delete", "forwarddelete": "delete", "forward_delete": "delete", "del": "delete", "spacebar": "space", " ": "space"}
    return {same.get(str(k).strip().lower() or "space", str(k).strip().lower()) for k in keys}


def _pressing(label: str, role: str | None, facts: dict[str, Any], ordered_: set[str]) -> tuple[str, str] | None:
    """What a control by this name would do, whichever way it is pressed."""
    button = role in mac.PRESSABLE
    if not label or len(label) > (240 if button and role != "AXLink" else 60) or role not in mac.PRESSABLE | {"AXGroup", "AXStaticText", "AXImage", "AXMenuItem"}:
        return None
    if len(label) > 60:  # a button that tells the whole order begins with what it does; a headline only has the word somewhere
        label = re.match(r"\S{0,8}(?: \S+){0,3}", label)[0]
    name = mac.short(label)
    if button and (_BUYS_BY_LINK if role == "AXLink" else _BUYS).search(label):
        row = facts["payment_row"] = mac.line_of(facts)  # check a yes against exactly what was read out
        return "money", f"要点「{name}」{f'（{row}）' if row else ''}，这会花钱。可以吗？"
    if _WIPE.search(label):
        return "wipe", f"要点「{name}」，删了就找不回来。可以吗？"
    if _ENDS.search(label) and (button or role == "AXMenuItem"):  # also when it was asked for: one word misheard, and everything that is open is gone
        return "leave", f"要点「{name}」吗？"
    owner = facts.get("owner") or facts.get("app") or ""
    if _DELETES.search(label) and button and "delete" not in ordered_ and owner not in _GIVES_BACK and not _BASKET.search(f"{label} {facts.get('place') or ''}"):
        return "delete", f"要点「{name}」吗？"
    if _SENDS_OUT.search(label) and button and _people(facts) and "send" not in ordered_ and not (_OPENS_EDITOR.match(label) and facts.get("nothing_written")):
        return "send", "字写好了。现在发出去吗？"
    return None


def activates(facts: dict[str, Any], keys: set[str]) -> str:
    """The button that Enter or Space would press: the one with the keyboard, else, for Enter, the blue one of the dialog."""
    if facts.get("focus_role") in ({"AXButton", "AXMenuButton", "AXPopUpButton", "AXLink"} if "enter" in keys else mac.PRESSABLE):
        facts["element"], facts["role"] = facts.get("focus"), facts["focus_role"]
        return str(facts.get("field") or "")
    if "enter" not in keys or facts.get("focus_role") == "AXTextArea":
        return ""
    try:
        from ApplicationServices import AXUIElementCreateApplication
        window = mac.attr(AXUIElementCreateApplication(mac.front_pid()), "AXFocusedWindow")
        button = mac.attr(window, "AXDefaultButton") if window is not None else None
        facts["element"], facts["role"] = button, "AXButton"
        return mac.text_of(button, ("AXTitle", "AXDescription")) if button is not None else ""
    except Exception:
        return ""


def refusal(cmd: Any, frame: Any, facts: dict[str, Any]) -> str | None:
    """Why this step is not done now, or None. `facts` is filled with what macOS says about the place it would go to."""
    verb, args, state = cmd.verb, cmd.args, scope.now()
    if fence and verb in ("open_app", "open_url"):
        return f"REFUSED: {IN_A_TEST}"
    if verb == "open_app":
        return None
    keys = _keys(args.get("keys", [])) if verb in ("press", "hotkey") else set()
    try:
        places = [screens.point(args[a], args[b], frame) for a, b in (("x", "y"), ("x1", "y1"), ("x2", "y2")) if a in args]
        facts |= {} if verb in ("open_url", "scroll") else mac.gather(verb, places)
    except Exception as exc:  # without facts nobody can tell what would be pressed
        return f"SCREEN CHANGED: macOS did not say what is there ({type(exc).__name__}). Look again."
    facts["named"] = cmd.raw.split("#", 1)[1].strip() if "#" in cmd.raw else ""
    facts["point"], facts["end"] = places[0] if places else None, places[-1] if places else None
    if fence:
        if verb == "scroll":
            facts["owner"] = (mac.top_at(*places[0]) or {}).get("owner")
        if fence not in (facts.get("owner"), facts.get("app") if verb in ("type", "press", "hotkey") else ""):
            return f"REFUSED: {IN_A_TEST}"
    if verb == "type" and not args.get("loose"):
        if facts.get("app") == mac.OWN_APP:
            return "SCREEN CHANGED: the keyboard is in Ariel's own box. Click the text field first."
        if facts.get("focus") is None and state.mute != facts.get("app"):
            return "SCREEN CHANGED: the keyboard is in no text field. Click the field first."
        if facts.get("focus_role") in mac.NO_FIELDS and not facts.get("draft"):  # a list takes letters as a search or as shortcuts
            return "SCREEN CHANGED: the keyboard is in a list, not in a text field; nothing was typed. Open or click the field first."
    if keys & {"enter", "space"} or keys in _ENTER_TOO or keys == {"cmd", "shift", "d"}:
        facts["activates"], facts["typed"], facts["place"] = activates(facts, keys), state.typed, facts.get("place") or mac.place()
    if verb in mac.CLICKS and _OPENS_EDITOR.match((facts.get("label") or "").strip()):
        facts["nothing_written"] = not str(mac.read_view().draft or "").strip()
    state.spending = None
    app = facts.get("owner") or facts.get("app") or ""
    if sends_unasked(verb, args, facts):
        return f"REFUSED: {UNKNOWN_VOICE}"
    if not state.may_send and sends(verb, args, facts):
        print(f"[GUARD] {verb} app={app} -> not sent, nobody said so", flush=True)
        return f"REFUSED: {WEB_SEND if facts.get('web_send') else NOT_TOLD}"
    found = danger(verb, args, facts, state.request if state.expects is None else "")  # "删吧" is the yes to the question, no new order
    print(f"[GUARD] {verb} app={app} role={facts.get('role') or facts.get('focus_role')} label={(facts.get('label') or '')[:30]!r} -> {found or 'ok'}", flush=True)
    if isinstance(found, str):
        return f"REFUSED: {found}"
    step = None
    if found and _in_shell(facts):  # there the command is what is said yes to
        step = Held(found[0], app, found[1], mac.letters(_pending(facts) + str(args.get("text") or "")))
    elif found:
        place = facts.get("place") or ""
        row = _payment_row(facts, state.expects) if found[0] == "money" else ""
        button = facts.get("element") if keys and found[0] == "money" else None
        step = Held(found[0], app, found[1], mac.letters(f"{facts.get('activates') or facts.get('label') or ''}{row}"), mac.letters(place if found[0] == "money" else mac.steady(place)), button, row, facts.get("element"))
    elif state.expects and state.expects.kind == "money" and keys in ({"enter"}, {"space"}) and not facts.get("activates") and not _in_shell(facts):
        # The payment button disappeared while the user answered.
        place = mac.letters(facts.get("place") or "")
        if app == state.expects.app and place == state.expects.place and not (facts.get("search") or facts.get("secure") or facts.get("focus_role") == "AXTextArea"):
            key = "回车" if "enter" in keys else "空格"
            step = Held("money", app, f"现在看不清会点到哪个按钮，可能会付款。还要按{key}吗？", "", place, facts.get("element"))
    if state.expects is not None and step != state.expects and not (state.expects.kind == "send" and sends(verb, args, facts)):
        state.agreed = [one for one in state.agreed if one is not state.expects]  # the yes was for what stood there then
        if keys and step and step.kind == "money":
            state.held = step
        return "SCREEN CHANGED: what the user agreed to is no longer there. Nothing was done. Look again."
    if step is not None and not (step.kind == "send" and state.may_send):  # said, or agreed to a moment ago
        granted = next((y for y in state.agreed if y.covers(step)), None)
        if granted is None:
            state.held = step
            return f"REFUSED: {step.question}"
        state.spending = granted if step.kind == "money" else None  # one yes, one payment; used up once it is really done
    if verb == "type":
        if _in_shell(facts):
            state.typed = f"{state.typed}{args.get('text') or ''}"[-4000:]
        facts["replace"] = bool(args.get("replace")) and bool(str(facts.get("value") or "").strip())
        facts["over"] = not facts["replace"]  # what is marked gives way to what is typed, as when a person types
    elif "enter" in keys or keys in (*_ENTER_TOO, {"ctrl", "c"}, {"ctrl", "u"}):
        state.typed = ""
    if verb in mac.CLICKS:
        # An app that says nothing about what is in it (a remote screen, some games): what the model sees there has to do.
        state.mute = facts.get("app") if not facts.get("label") and facts.get("role") in mac.MUTE and mac.typing_nowhere() else None
        state.hit = (mac.there(facts), facts.get("element") if facts.get("role") in mac.SWITCHES else None)
        print(f"[free hit] {state.hit[0]}", flush=True)
        if verb == "drag" and len(places) > 1:
            try:
                state.hit = (f"{state.hit[0]}，放到{mac.there(mac.gather('click', places[1:]))}", None)
            except Exception:
                pass
    return None
