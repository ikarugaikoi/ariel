"""The caret goes between the words that are named, and nothing goes out before the user has said so."""
import asyncio
from types import SimpleNamespace

import pytest

from skydive_agent.actions import fields, guard, hands, mac, scope, screens
from skydive_agent.agent import frames, free, steps
from skydive_agent.agent.free import FreeAgent
from tests.fakes import REAL, agent, ok, tell
from tests.test_free import chat_box

W = "为什么刚刚会出现这种情况？"


class Field:
    """A text box: role, words, caret, a place on the screen, and what is around it."""
    def __init__(self, text="", span=None, role="AXTextArea", rect=(100, 895, 800, 30), up=None, deaf=False):
        self.text, self.role, self.rect, self.up, self.deaf = text, role, rect, up, deaf
        self.span = span if span is not None else (len(text.encode("utf-16-le")) // 2, 0)


@pytest.fixture
def ax(monkeypatch):
    def attr(el, name):
        if not isinstance(el, Field):
            return None
        raw = el.text.encode("utf-16-le")
        return {"AXRole": el.role, "AXValue": el.text, "AXParent": el.up, "AXSelectedText": raw[2 * el.span[0]:2 * sum(el.span)].decode("utf-16-le")}.get(name)

    def select(el, start, length):
        if not el.deaf:
            el.span = (start, length)
        return True
    monkeypatch.setattr(mac, "attr", attr)
    monkeypatch.setattr(mac, "span_of", lambda el: el.span)
    monkeypatch.setattr(fields, "_select", select)
    monkeypatch.setattr(mac, "rect_of", lambda el: el.rect)


# ---------------------------------------------------------------- the caret

@pytest.mark.parametrize("listens,asked", [("always", []), ("its own word", [False]), ("another", [False, True]), ("never", [False, True])])
def test_a_field_that_says_nothing_is_asked_until_it_can_be_read(monkeypatch, listens, asked):
    """after an update ChatGPT was asked with the word of Electron, which it did not know, and nobody looked whether it had helped."""
    tried, back = [], []
    monkeypatch.setattr(mac, "wake", lambda pid, again=False, every=False: tried.append(every) or True)
    monkeypatch.setattr(mac, "let_sleep", back.append)
    monkeypatch.setattr(fields, "_pids", lambda app: [7])
    monkeypatch.setattr(fields, "_around_caret", lambda app: ("", "", "") if listens == "always" or listens == "its own word" and tried or listens == "another" and True in tried else None)
    assert REAL["wake_field"]("com.openai.codex", lambda: True, patience=.02) == (listens != "never")
    assert tried == asked and back == ([7] if listens == "never" else [])  # what did not help does not stay


def test_nobody_goes_on_asking_when_the_dictation_is_over(monkeypatch):
    tried = []
    monkeypatch.setattr(mac, "wake", lambda pid, again=False, every=False: tried.append(every) or True)
    monkeypatch.setattr(fields, "_pids", lambda app: [7])
    monkeypatch.setattr(fields, "_around_caret", lambda app: None)
    assert REAL["wake_field"]("com.openai.codex", lambda: False) and tried == [False]


def test_a_program_that_is_still_starting_is_asked_again(monkeypatch):
    answers, slept = [False, False, True], []
    monkeypatch.setattr(fields, "_pids", lambda app: [7])
    monkeypatch.setattr(fields, "_around_caret", lambda app: None)
    monkeypatch.setattr(mac, "wake", lambda pid, again=False, every=False: answers.pop(0))
    monkeypatch.setattr(fields.time, "sleep", slept.append)
    fields.rouse("com.openai.codex")
    assert not answers and slept == [1, 1]


def test_a_browser_is_known_by_what_is_in_it(monkeypatch, tmp_path):
    import AppKit
    app = SimpleNamespace(bundleURL=lambda: SimpleNamespace(path=lambda: str(tmp_path)), bundleIdentifier=lambda: "com.openai.codex")
    monkeypatch.setattr(AppKit, "NSRunningApplication", SimpleNamespace(runningApplicationWithProcessIdentifier_=lambda pid: app))
    assert not mac._browser(7)
    helper = lambda name: (tmp_path / f"Contents/Frameworks/{name} Framework.framework/Versions/Current/Helpers/browser_crashpad_handler")  # noqa: E731
    for name, browser in (("Electron", False), ("Codex", True)):
        helper(name).parent.mkdir(parents=True); helper(name).touch()
        assert mac._browser(7) == browser


@pytest.mark.parametrize("text,a,goal", [
    (W, {"after": "为什么"}, 3), (W, {"before": "出现"}, 6), (W, {"after": "刚", "nth": 2}, 5), (W, {"after": "刚", "nth": -1}, 5), (W, {"to": "start"}, 0), (W, {"to": "end"}, len(W)),
    ("a，b,c", {"after": ",", "nth": 1}, 4), ("The  Trend is", {"after": "the trend"}, 10), ("ＯＫ 好", {"after": "ok"}, 2), ("一\n二\n三", {"before": "三"}, 4),
])
def test_the_place_is_found_by_the_words(text, a, goal):
    assert fields.caret_goal(text, a.get("after", ""), a.get("before", ""), a.get("to", ""), a.get("nth", 0)) == goal


def test_a_place_that_cannot_be_told_is_not_guessed():
    twice = fields.caret_goal(W + W, "为什么")
    assert "2 处" in twice and "nth" in twice and "【为什么】刚刚" in twice
    assert "没有“怎么”" in fields.caret_goal(W, "怎么") and "只有 1 处" in fields.caret_goal(W, "为什么", nth=3) and isinstance(fields.caret_goal(W), str)


@pytest.mark.parametrize("span,says", [((3, 0), "光标在“为什么”和“刚刚会出现这”中间"), ((0, 0), "最前面"), ((13, 0), "最后面"), ((3, 2), "选中了“刚刚”"), ((99, 0), ""), ])
def test_where_the_caret_stands_is_said(ax, span, says):
    said = fields.where_caret(Field(W, span), W)
    assert says in said and bool(said) == bool(says)
    assert fields.where_caret(Field("", (0, 0)), "") == "" and fields.where_caret(Field(W, None), None) == ""


def test_a_smiley_counts_as_macos_counts(ax):
    text = "好😀的👨‍👩‍👧呀"
    box = Field(text)
    assert fields.move_caret(box, text, fields.caret_goal(text, "的")) is True and box.span == (4, 0) and fields.where_caret(box, text) == "光标在“好😀的”和“👨‍👩‍👧呀”中间"
    assert fields._steps(text) == 5


def test_typing_goes_on_where_the_caret_was_put(ax):
    box = Field(W)
    assert fields.move_caret(box, W, 3) is True and fields.caret_placed() is box
    fields.prepare_typing({"focus": box, "value": W})
    assert box.span == (3, 0) and fields.caret_placed() is None  # once
    for change in ("text", "span"):
        fields.move_caret(box, box.text, 3)
        setattr(box, change, W + "。" if change == "text" else (5, 0))  # the user went on typing, or clicked elsewhere
        assert fields.caret_placed() is None
        there = box.span
        fields.prepare_typing({"focus": box, "value": box.text})
        assert box.span == there


def writer(tmp_path, monkeypatch, box, *replies):
    """Ariel in front of this very box, with keys that do what keys do."""
    done = []

    async def execute(cmd, frame):
        if cmd.verb != "say":
            done.append(cmd.raw)
        if cmd.verb == "type":
            if cmd.args.get("replace"):
                box.text, box.span = "", (0, 0)
            fields.prepare_typing({"focus": box, "value": box.text})
            at, text = box.span[0], cmd.args["text"]
            box.text, box.span = box.text[:at] + text + box.text[at + box.span[1]:], (at + len(text), 0)
        elif cmd.verb == "press" and cmd.args["keys"][0] in ("left", "right"):
            box.span = (max(0, min(len(box.text), box.span[0] + (1 if cmd.args["keys"] == ["right"] else -1))), 0)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, *replies, execute=execute)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (box, box.text))
    monkeypatch.setattr(fields, "typing_somewhere", lambda: True)
    monkeypatch.setattr(fields, "field_at", lambda x, y, frame: True)
    return me, done


@pytest.mark.parametrize("deaf", [False, True])  # an app in which macOS cannot move the caret: by the arrow keys
def test_words_go_in_between(tmp_path, monkeypatch, ax, deaf):
    box = Field(W, deaf=deaf)
    me, done = writer(tmp_path, monkeypatch, box, [("type", {"text": "你会", "after": "为什么", "x": 500, "y": 843})], "加好了。", [("caret", {"before": "情况"})], "好了。", [("type", {"text": "糟糕的"})], "加好了。")

    async def three():
        await tell(me, "在为什么后面加入你会这两个字")
        assert box.text == "为什么你会刚刚会出现这种情况？" and not [d for d in done if d.startswith("click")]  # it is in that field already
        await tell(me, "把光标移到情况前面")
        assert box.span[0] == box.text.index("情况")
        await tell(me, "加上糟糕的")
        assert box.text == "为什么你会刚刚会出现这种糟糕的情况？"
    asyncio.run(three())
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "字写进去了" in told[0] and "光标放好了" in told[1]


def test_a_place_among_the_words_replaces_nothing(tmp_path, monkeypatch, ax):
    box = Field(W)
    me, _ = writer(tmp_path, monkeypatch, box, [("type", {"text": "糟糕的", "before": "情况", "replace": True})], "加好了。")
    asyncio.run(tell(me, "在情况前面加糟糕的"))
    assert box.text == "为什么刚刚会出现这种糟糕的情况？"


def test_nothing_is_written_where_the_words_are_not(tmp_path, monkeypatch, ax):
    box = Field(W)
    me, done = writer(tmp_path, monkeypatch, box, [("type", {"text": "你会", "after": "怎么"})], [("type", {"text": "你会", "after": "刚"})], [("caret", {"after": "刚", "nth": "x"})], "没找到。")
    asyncio.run(tell(me, "在怎么后面加你会"))
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert box.text == W and not done and "没有“怎么”" in told[0] and "所以没有写" in told[0] and "2 处" in told[1] and "nth" in told[2]


def test_the_users_hand_comes_first(tmp_path, monkeypatch, ax):
    box = Field(W)
    me, done = writer(tmp_path, monkeypatch, box, [("caret", {"after": "为什么"})], "好了。")
    monkeypatch.setattr(hands, "free", lambda: False)
    assert "我停手" in asyncio.run(tell(me, "把光标移到为什么后面"))["message"] and box.span == (13, 0)


# ---------------------------------------------------------------- a click into the box stays there

@pytest.mark.parametrize("what", ["输入框里“为什么”后面的位置", "输入框中间", "输入框里的文字", "“为什么”后面"])
def test_the_words_in_a_box_are_in_the_box(monkeypatch, ax, what):
    """Claude's window as macOS told of it: every click at 845 was sent to 782."""
    window = Field(role="AXWindow", rect=(0, 0, 1920, 1080))
    page = Field(role="AXGroup", rect=(600, 100, 1300, 850), up=window)
    box, words, space = Field(W, up=page), Field(W, role="AXStaticText"), Field(role="AXGroup", up=page)
    words.up = box

    def top(px, py):
        return {"role": "AXStaticText", "label": W, "inherited": False, "element": words, "line": ""} if 895 <= py <= 925 else {"role": "AXGroup", "label": "チャットメッセージ チャットメッセージ", "inherited": True, "element": space, "line": ""}

    async def locate(image, what_, px, py):
        return []
    monkeypatch.setattr(mac, "top_at", top)
    monkeypatch.setattr(mac, "_box_of", lambda el: box)
    monkeypatch.setattr(screens, "bounds", lambda frame: (0.0, 0.0, 1920.0, 1080.0))
    frame = SimpleNamespace(height=1080, width=1920, display_id=None)
    me = SimpleNamespace(rt=SimpleNamespace(eyes=SimpleNamespace(latest=frame)), brain=SimpleNamespace(locate=locate, edge=0), aimed=None)
    for look in (True, False):
        assert asyncio.run(FreeAgent._aim(me, b"", what, 380, 845, look)) == (380, 845)
    if "框" in what:
        assert [round(v) for v in asyncio.run(FreeAgent._aim(me, b"", what, 380, 912))] == [380, 844]  # and a height in pixels is still one


TAB = "一只猫的一天，从早到晚都在睡觉_哔哩哔哩_bilibili"


@pytest.mark.parametrize("tab", [TAB, "Sign in", ""])
@pytest.mark.parametrize("boxes", [[(384, 422, 615, 437)], []])
def test_on_an_upright_display_the_middle_of_a_page_is_no_tab(monkeypatch, ax, tab, boxes):
    """the reaction test on the display that stands upright: "Click anywhere" was sent from the page into the row of tabs,
    three times, because 350 could also be pixels, and "bilibili" has the "li" of "Click"."""
    page = Field(role="AXGroup", rect=(0, 418, 1080, 540))

    def top(px, py):
        if 335 <= py <= 362:
            return {"role": "AXRadioButton", "label": tab, "inherited": False, "element": page, "line": ""}
        text = "Click anywhere to start." if 810 <= py <= 838 else ""
        return {"role": "AXStaticText" if text else "AXGroup", "label": text, "inherited": False, "element": page, "line": ""}

    async def locate(image, what, px, py):
        return boxes
    monkeypatch.setattr(mac, "top_at", top)
    monkeypatch.setattr(mac, "_box_of", lambda el: None)
    monkeypatch.setattr(screens, "bounds", lambda frame: (0.0, 0.0, 1080.0, 1920.0))
    frame = SimpleNamespace(height=1920, width=1080, display_id=None)
    me = SimpleNamespace(rt=SimpleNamespace(eyes=SimpleNamespace(latest=frame)), brain=SimpleNamespace(locate=locate, edge=0), aimed=None)
    for what in ("蓝色测试区域，写着 Click anywhere to start", "424 ms，Click to keep going"):
        x, y = asyncio.run(FreeAgent._aim(me, b"", what, 500, 350))
        assert 350 <= y <= 430, (what, y)


@pytest.mark.parametrize("name,what,same", [
    (TAB, "Click anywhere to start", False), ("blender blender", "对话「启动图片压缩任务」", False), ("Sign in to Claude", "登录 login", False), ("Tools", "Too many", False),
    (TAB, "哔哩哔哩的标签", True), ("Human Benchmark - Reaction Time Test", "标签栏里的 Human B... 标签", True), ("設定", "设定 設定按钮", True), ("Settings…", "setting 按钮", True),
    ("発送", "发送按钮", False), ("OK", "对话框里的 OK", True), ("Q4", "Q4 那一行", True), ("2026-12", "2026 年 12 月", True), ("L", "Click", False), ("送信", "送信按钮", True), ("5", "数字 5", True), ("5", "15", False)])
def test_what_belongs_to_a_name(name, what, same):
    assert mac.akin(name, what) is same


# ---------------------------------------------------------------- written is not sent

@pytest.mark.parametrize("app", ["com.anthropic.claudefordesktop", "com.openai.codex", "jp.naver.line.mac"])
def test_it_is_written_and_waits_for_the_word(tmp_path, monkeypatch, app):
    execute, done = chat_box(monkeypatch, app=app)
    ask = ("type", {"text": "这个怎么弄？", "x": 500, "y": 900, "enter": True})
    me, _ = agent(tmp_path, monkeypatch, [ask], "写好了，还没发。", [("key", {"keys": "enter"})], "发了。", [ask, ("click", {"x": 950, "y": 900, "what": "发送"})], "写好了，还没发。", [("key", {"keys": "enter"})], "发了。", execute=execute)
    sent = lambda: [d for d in done if d == "press enter" or d.startswith("click 950")]  # noqa: E731

    async def day():
        await tell(me, "问问他这个怎么弄")
        assert any(d.startswith("type") for d in done) and not sent() and "用户没说发" in str(me.turns) and me.asked is None
        await tell(me, "发吧")
        assert len(sent()) == 1
        done.clear()
        await tell(me, "再问一遍")
        assert not sent()
        await tell(me, "可以")  # a yes to "还没发"
        assert len(sent()) == 1
    asyncio.run(day())


@pytest.mark.parametrize("then,sent", [("nothing", True), ("the user changes it", True), ("another chat", False), ("esc", False), ("a mail comes in", True), ("the keyboard has left the box", True), ("another box", False)])
def test_a_yes_is_for_the_box_it_was_said_about(tmp_path, monkeypatch, then, sent):
    """ "写好了，还没发" to 小王; then 小李's chat was opened, where a draft of the user's own stood; "可以" sent that."""
    execute, done = chat_box(monkeypatch, app="jp.naver.line.mac")
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "我到了", "x": 500, "y": 900})], "写好了，还没发。", [("key", {"keys": "enter"})], "好。", execute=execute)
    now = {"title": "LINE (3)", "recipient": "小王", "draft": "我到了", "field": "box"}
    monkeypatch.setattr(free, "view", lambda: mac.Snapshot(((7, 70, (0, 0, 9, 9)),), 7, now["title"], now["recipient"], now["field"], now["draft"]))

    async def both():
        await tell(me, "跟小王说我到了")
        assert me.offers_to_send()
        if then == "the user changes it":
            now["draft"] = "我到楼下了"
        elif then == "another chat":
            now.update(recipient="小李", draft="预算还没批")
        elif then == "a mail comes in":
            now["title"] = "LINE (4)"
        elif then == "the keyboard has left the box":
            now.update(field=None, draft=None)
        elif then == "another box":
            now["field"] = "search"
        elif then == "esc":
            me.rt.call_off()
            assert not me.offers_to_send()
        await tell(me, "可以")
    asyncio.run(both())
    assert ("press enter" in done) == sent


def test_a_yes_to_something_else_sends_nothing(tmp_path, monkeypatch):
    execute, done = chat_box(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, "日历打开了。", [("key", {"keys": "enter"})], "好。", execute=execute)
    asyncio.run(tell(me, "打开日历"))
    asyncio.run(tell(me, "可以"))
    assert "press enter" not in done


def test_enter_that_sends_nothing_needs_no_word(tmp_path, monkeypatch):
    for app, role, search in (("com.apple.Notes", "AXTextArea", False), ("com.apple.Safari", "AXTextField", True), ("com.apple.mail", "AXTextArea", False), ("com.apple.finder", "AXTextField", False)):
        execute, done = chat_box(monkeypatch, app=app, role=role, search=search)
        me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "黄油", "enter": True})], "好了。", execute=execute)
        asyncio.run(tell(me, "写上黄油"))
        assert "press enter" in done, app


@pytest.mark.parametrize("label,goes_out", [("送信", True), ("メッセージを送信", True), ("送信済み", False), ("送信を取り消す", False), ("添付", False)])
def test_buttons_that_send(label, goes_out):
    assert guard.sends("click", {}, {"owner": "jp.naver.line.mac", "label": label, "role": "AXButton"}) == goes_out
    assert not guard.sends("click", {}, {"owner": "com.apple.finder", "label": label, "role": "AXButton"})


@pytest.mark.parametrize("said,words,after,part", [("把光标移到牛奶后面", "牛奶 两盒", True, "牛奶"), ("在这种后面加上奇怪的三个字", "这种情况", True, "这种"), ("把光标放到 but 前面", "significant, but", False, "but"), ("移到牛奶后面", "牛奶", True, ""),
                                                  ("放在牛奶那一行的末尾", "牛奶 两盒", True, ""), ("把光标移到位什么后面", "为什么", True, ""), ("移到三点后面", "3点", True, ""), ("到 The Trend 后面", "the trend", True, "")])
def test_only_the_words_the_user_said(said, words, after, part):
    assert fields.too_many_words(said, words, after) == part


def test_it_is_reminded_once_of_the_words(tmp_path, monkeypatch, ax):
    box = Field("牛奶 两盒")
    me, _ = writer(tmp_path, monkeypatch, box, [("caret", {"after": "牛奶 两盒"})], [("caret", {"after": "牛奶"})], "好了。", [("caret", {"after": "牛奶 两盒"})], [("caret", {"after": "牛奶 两盒"})], "好了。")

    async def twice():
        await tell(me, "把光标移到牛奶后面")
        assert box.span == (2, 0) and "只说了“牛奶”" in str(me.turns)
        await tell(me, "把光标移到牛奶后面")
        assert box.span == (5, 0)  # it stays with it
    asyncio.run(twice())


def test_what_is_to_go_out_is_not_left_lying(tmp_path, monkeypatch):
    execute, done = chat_box(monkeypatch, app="jp.naver.line.mac")
    for said, reminded in (("发给小王，说我晚点到", True), ("跟小王说我晚点到", False)):
        me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "我晚点到", "x": 500, "y": 900})], [("type", {"text": "我晚点到"})], "好了。", execute=execute)
        asyncio.run(tell(me, said))
        told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
        assert [t.count("已经说了要发") for t in told] == [int(reminded)] * 2


@pytest.mark.parametrize("now,what,clicks", [("暂停", "播放键", 1), ("播放", "播放键", 2), ("播放 播放", "播放键", 2), ("暂停 暂停", "播放键", 1), ("暂停", "暂停键", 2), ("", "播放键", 2)])
def test_what_has_worked_is_not_taken_back(tmp_path, monkeypatch, now, what, clicks):
    """ "继续放": it clicked play, saw no difference, and clicked again: paused."""
    done = []

    async def execute(cmd, frame):
        if cmd.verb != "say":
            done.append(cmd.raw)
            scope.now().hit = ("按钮“播放”", None)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [("click", {"x": 137, "y": 611, "what": "播放键"})], [("click", {"x": 137, "y": 610, "what": what})], "放了。", execute=execute)
    monkeypatch.setattr(mac, "top_at", lambda x, y: {"role": "AXButton", "label": now})
    asyncio.run(tell(me, "继续放"))
    assert len(done) == clicks and ("已经起了作用，这个键" in str(me.turns)) == (clicks == 1)


@pytest.mark.parametrize("after,clicks", [(0.9, 1), (30, 2)])
def test_a_page_that_is_slow_to_show_it(tmp_path, monkeypatch, after, clicks):
    """The icon changes a second after the click; the second click came after 0.7 s."""
    import time
    done = []

    async def execute(cmd, frame):
        if cmd.verb != "say":
            done.append(time.monotonic())
            scope.now().hit = ("按钮“播放”", None)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [("click", {"x": 137, "y": 611, "what": "播放键"})], [("click", {"x": 137, "y": 610, "what": "播放键"})], "放了。", execute=execute)
    monkeypatch.setattr(frames, "nothing_new", lambda a, b: True)
    monkeypatch.setattr(mac, "top_at", lambda x, y: {"role": "AXButton", "label": "暂停" if done and time.monotonic() - done[0] > after else "播放"})
    asyncio.run(tell(me, "继续放"))
    assert len(done) == clicks and (clicks == 1 or 1.4 < done[1] - done[0] < 2.6)


def test_an_address_bar_completes_what_is_typed(tmp_path, monkeypatch):
    """ "youtube" stands there as "youtube.com" at once: that is no reason not to press enter. In a chat it would be."""
    for search, app in ((True, "com.apple.Safari"), (False, "com.anthropic.claudefordesktop")):
        execute, done = chat_box(monkeypatch, app=app, search=search)
        monkeypatch.setattr(fields, "field_holds", lambda text, whole=False: not whole)
        me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "youtube", "replace": True, "enter": True})], "好了。", execute=execute)
        asyncio.run(tell(me, "打开 youtube，发出去"))
        assert ("press enter" in done) == search
