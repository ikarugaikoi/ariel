"""What macOS says about a place, and what is done with it before anything is pressed."""
import asyncio

import pytest

from skydive_agent.actions import fields, guard, mac, scope
from skydive_agent.actions.executor import NOT_ARRIVED, NOT_CLEARED, Executor
from skydive_agent.types import ActionCommand
from tests.fakes import BOX, REAL, agent, tell

CLICK = ActionCommand("click", {"x": 500, "y": 500}, "click 500 500 # 保存")


def refused(cmd, facts=None):
    guard.begin("看看")
    return guard.refusal(cmd, None, {} if facts is None else facts)


def test_where_macos_says_nothing_nothing_is_done(monkeypatch):
    def boom(*a):
        raise PermissionError
    monkeypatch.setattr(mac, "gather", boom)
    assert "macOS did not say" in refused(CLICK) and "macOS did not say" in refused(ActionCommand("press", {"keys": ["enter"]}, "press enter"))


def test_a_see_through_pet_does_not_hide_the_app_behind_it(monkeypatch):
    import ApplicationServices as AS
    monkeypatch.setattr(AS, "AXIsProcessTrusted", lambda: True)
    monkeypatch.setattr(mac, "front_pid", lambda: 2)
    monkeypatch.setattr(mac, "bundle", lambda pid: {1: "io.github.ikarugaikoi.companion", 2: "com.anthropic.claudefordesktop"}.get(pid, ""))
    monkeypatch.setattr(mac, "control_at", lambda pid, x, y: {"role": "AXMenuBar", "label": "", "inherited": False} if pid == 1 else {"role": "AXButton", "label": "送信", "inherited": False})
    monkeypatch.setattr(mac, "_owners_at", lambda x, y: [(1, 3), (2, 0)])
    facts = REAL["gather"]("click", [(5, 5)])
    assert facts["label"] == "送信" and facts["owner"] == "com.anthropic.claudefordesktop"
    monkeypatch.setattr(mac, "control_at", lambda pid, x, y: {"role": "AXButton", "label": "关闭", "inherited": False})
    assert REAL["gather"]("click", [(5, 5)])["owner"] == "io.github.ikarugaikoi.companion"


@pytest.mark.parametrize("err,sent", [(0, 0), (-25204, 0), (-25202, 1), (-25205, 1), (-25206, 1)])
def test_a_press_that_may_have_worked_is_not_followed_by_a_click(monkeypatch, err, sent):
    import ApplicationServices as AS
    monkeypatch.setattr(AS, "AXUIElementPerformAction", lambda el, name: err)
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.x", "owner": "com.x", "role": "AXButton", "label": "保存", "press": object()})
    clicks = []

    class Hands(Executor):
        async def send(self, verb, args, frame, facts):
            clicks.append(verb)
    guard.begin("点保存")
    assert asyncio.run(Hands().execute(CLICK, None)).ok and len(clicks) == sent


class Box(Executor):
    """A field that does what is typed, or not."""
    def __init__(self, monkeypatch, text="", deaf_to=()):
        self.text, self.marked, self.deaf, self.keys = text, "", deaf_to, []
        monkeypatch.setattr(mac, "gather", lambda verb, points: {**BOX, "app": "com.apple.Notes", "focus": self, "value": self.text, "draft": self.text})
        monkeypatch.setattr(mac, "attr", lambda el, name: {"AXValue": self.text, "AXSelectedText": self.marked, "AXRole": "AXTextArea"}.get(name))
        monkeypatch.setattr(mac, "span_of", lambda el: (0, len(self.marked)) if self.marked else (len(self.text), 0))
        for name in ("still_there", "all_selected", "cleared", "marked"):
            pass
        monkeypatch.setattr(fields, "still_there", lambda facts, selected=False: True)

    async def send(self, verb, args, frame, facts):
        key = "+".join(args.get("keys") or [args.get("text", "")])
        self.keys.append(key)
        if key in self.deaf:
            return
        if key == "cmd+a":
            self.marked = self.text
        elif key == "delete":
            self.text, self.marked = "" if self.marked == self.text else self.text.replace(self.marked, "", 1), ""
        elif verb == "type":
            self.text += args["text"]


def typed(box, text, **more):
    guard.begin("写上")
    return asyncio.run(box.execute(ActionCommand("type", {"text": text, **more}, "type"), None))


def test_a_new_version_takes_the_place_of_the_old_one(monkeypatch):
    box = Box(monkeypatch, "旧的话")
    assert typed(box, "新的话", replace=True).ok and box.text == "新的话" and box.keys == ["cmd+a", "delete", "新的话"]
    box = Box(monkeypatch, "旧的话")
    assert typed(box, "，再加一句").ok and box.text == "旧的话，再加一句"


def test_what_could_not_be_taken_out_or_did_not_arrive_is_said(monkeypatch):
    box = Box(monkeypatch, "旧的话", deaf_to=("delete",))
    assert typed(box, "新的话", replace=True).error == NOT_CLEARED and "新的话" not in box.keys
    box = Box(monkeypatch, "旧的话", deaf_to=("新的话",))
    assert typed(box, "新的话").error == NOT_ARRIVED


def test_with_control_switched_off_nothing_goes_out_but_words(monkeypatch):
    box = Box(monkeypatch, "旧的话")
    box.off, spoken = True, []

    async def say(text, ask):
        spoken.append(text)
    box.say = say
    assert typed(box, "新的话").simulated and box.keys == []
    asyncio.run(box.execute(ActionCommand("say", {"text": "好"}, "say"), None))
    assert spoken == ["好"]


def test_a_cough_while_the_old_words_are_taken_out_is_a_cough(monkeypatch):
    """Not a field that cannot be cleared: it is tried again when it was nothing, and nothing is told to the model."""
    for at in (1, 2):
        box = Box(monkeypatch, "旧的话")
        box.stopped = lambda box=box, at=at: "REFUSED: voice resumed" if len(box.keys) == at else None
        assert typed(box, "新的话", replace=True).error == "REFUSED: voice resumed" and "新的话" not in box.keys
        box.stopped = lambda: None
        assert typed(box, "新的话", replace=True).ok and box.text == "新的话"


def test_the_user_begins_to_speak_during_the_checks(monkeypatch):
    box, n = Box(monkeypatch), []
    box.stopped = lambda: n.append(1) or ("REFUSED: voice resumed" if len(n) > 1 else None)
    assert "voice resumed" in typed(box, "x").error and box.keys == []


def test_only_ariels_own_untouched_text_is_its_own():
    me = {"focus": "a box", "draft": ""}
    fields.note_typed("AB", me)
    assert mac.is_own({"focus": "a box", "draft": "AB\n"}) and not mac.is_own({"focus": "a box", "draft": "A B"}) and not mac.is_own({"focus": "another", "draft": "AB"})
    fields.note_typed("接在后面", {"focus": "a box", "draft": "用户写的"})
    assert not mac.is_own({"focus": "a box", "draft": "用户写的接在后面"})


@pytest.mark.parametrize("asked,now,ok", [("購入 ¥1,280", "購入 ¥1,280", True), ("購入 ¥1,280", "購入 ¥9,800", False), ("購入", "注文を確定", True)])
def test_a_yes_to_one_sum_is_none_to_another(asked, now, ok):
    held = lambda label: guard.Held("money", "com.apple.Safari", "?", label, "店")  # noqa: E731
    assert held(asked).covers(held(now)) == ok


def test_after_a_yes_only_that_very_thing_is_done(monkeypatch):
    page = {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "購入する", "place": "店"}
    monkeypatch.setattr(mac, "gather", lambda verb, points: dict(page))
    guard.begin("买这个")
    assert "REFUSED" in guard.refusal(CLICK, None, {})
    guard.grant(guard.held())
    assert guard.refusal(CLICK, None, {}) is None
    guard.spent_yes()
    for change in ({"label": "カートに戻る"}, {"place": "別の店"}):  # the page has moved on, or the user has gone to another one
        guard.begin("买这个")
        assert "REFUSED" in guard.refusal(CLICK, None, {})
        guard.grant(guard.held())
        before = dict(page)
        page.update(change)
        assert "agreed" in guard.refusal(CLICK, None, {})
        guard.no_longer_expected()
        page.update(before)
        assert "REFUSED" in guard.refusal(CLICK, None, {}) and guard.held()  # and is asked about again


@pytest.mark.parametrize("said", ["可以", "删吧", "删掉", "可以，删吧"])
def test_the_yes_may_name_what_was_asked_about(monkeypatch, said):
    """"删吧" is an order of its own: then nothing had to be asked, and the step that was agreed to was not found."""
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "削除", "place": "アルバム"})
    guard.begin("看看这个相册")
    assert "REFUSED" in guard.refusal(CLICK, None, {}) and (held := guard.held()).kind == "delete" and guard.agrees("delete", said)
    guard.begin(said)
    guard.grant(held)
    assert guard.refusal(CLICK, None, {}) is None


def test_a_number_in_the_title_that_counts_up_is_no_other_page(monkeypatch):
    page = {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "削除", "place": "(3) フォーラム"}
    monkeypatch.setattr(mac, "gather", lambda verb, points: dict(page))
    for label, still in (("削除", True), ("購入する", False)):
        page.update(label=label, place="(3) フォーラム")
        guard.begin("看看")
        guard.refusal(CLICK, None, {})
        guard.grant(guard.held())
        page["place"] = "(4) フォーラム"
        assert (guard.refusal(CLICK, None, {}) is None) == still


def test_a_yes_to_one_command_is_none_to_the_next(monkeypatch):
    shell = {"app": "com.apple.Terminal", "focus": 1, "focus_role": "AXTextArea", "draft": "sam$ rm -rf old", "place": "zsh"}
    monkeypatch.setattr(mac, "gather", lambda verb, points: dict(shell))
    enter = ActionCommand("press", {"keys": ["enter"]}, "press enter")
    guard.begin("把那个旧文件夹删了")
    scope.now().typed = "rm -rf old"  # what Ariel has typed there since the last enter
    assert "REFUSED" in guard.refusal(enter, None, {})
    held = guard.held()
    guard.begin("可以")
    guard.grant(held)
    assert guard.refusal(enter, None, {}) is None
    guard.spent_yes()
    shell["draft"] = "sam$ rm -rf old\nkit$ sudo rm -rf ~/Documents"
    assert "REFUSED" in guard.refusal(enter, None, {})


def test_no_question_is_left_over_for_the_next_request():
    scope.now().held, scope.now().agreed = guard.Held("money", "a", "?"), [guard.Held("money", "a", "?")]
    guard.begin("别的")
    assert guard.held() is None and scope.now().agreed == [] and scope.now().expects is None


def shop(monkeypatch, row):
    page = {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "購入する", "place": "店", "line": row}
    monkeypatch.setattr(mac, "gather", lambda verb, points: dict(page))
    return page


def test_the_same_button_in_another_row_buys_something_else(monkeypatch):
    """While the question was open the list moved: under the pointer was the one for ¥9,000."""
    page = shop(monkeypatch, "イヤホン ¥100")
    guard.begin("买耳机")
    assert "イヤホン ¥100" in guard.refusal(CLICK, None, {})  # and it is said what is bought
    guard.grant(guard.held())
    page["line"] = "カメラ ¥9,000"
    assert "agreed" in guard.refusal(CLICK, None, {})
    guard.no_longer_expected()
    assert "REFUSED" in guard.refusal(CLICK, None, {})


@pytest.mark.parametrize("key,default", [("enter", False), ("space", False), ("enter", True)])
def test_the_key_that_buys_something_is_asked_about_by_its_row(monkeypatch, key, default):
    import ApplicationServices as AS
    monkeypatch.setattr(AS, "AXUIElementCreateApplication", lambda pid: "shop")
    page = {"app": "com.apple.Safari", "place": "店"}
    if not default:
        page.update(focus_role="AXButton", focus="buy", field="購入する")
    tree = {"shop": {"AXFocusedWindow": "shop", "AXDefaultButton": "buy"}, "buy": {"AXTitle": "購入する", "AXParent": "row"},
            "row": {"AXChildren": ["item"]}, "item": {"AXRole": "AXStaticText", "AXValue": "耳机 ¥100"}}
    monkeypatch.setattr(mac, "attr", lambda el, name: tree[el].get(name))
    monkeypatch.setattr(mac, "rect_of", lambda el: (0, 0, 150, 30))
    monkeypatch.setattr(mac, "gather", lambda *a: dict(page))
    cmd = ActionCommand("press", {"keys": [key]}, "press " + key)
    guard.begin("买耳机")
    assert "耳机 ¥100" in guard.refusal(cmd, None, {})
    guard.grant(guard.held())
    tree["item"]["AXValue"] = "相机 ¥9000"  # the same control, another item
    assert guard.refusal(cmd, None, {}) and "相机 ¥9000" in guard.held().question


@pytest.mark.parametrize("other", ["another button", None])
def test_a_changed_or_lost_payment_button_needs_a_fresh_yes(tmp_path, monkeypatch, other):
    page = {"app": "com.apple.Safari", "place": "店", "focus_role": "AXButton", "focus": "button", "field": "購入する"}
    monkeypatch.setattr(mac, "gather", lambda *a: dict(page))
    monkeypatch.setattr(mac, "attr", lambda *a: None)  # no row to compare
    sent = []

    class Hands(Executor):
        async def send(self, verb, args, frame, facts):
            sent.append(args["keys"])
    me, _ = agent(tmp_path, monkeypatch, [("key", {"keys": "enter"})], "好了。")
    me.rt.executor = Hands()
    asyncio.run(tell(me, "买这个"))
    assert me.open_question() == "money"
    page.update(focus=other, field="購入する" if other else "")
    asyncio.run(tell(me, "可以"))
    assert not sent and me.open_question() == "money" and len(me.brain.seen) == 1
    asyncio.run(tell(me, "可以"))
    assert sent == [["enter"]] and me.asked is None


def test_one_yes_goes_out_once_whatever_the_app_says_of_it(monkeypatch):
    shop(monkeypatch, "イヤホン ¥100")
    out = []

    class Hands(Executor):
        async def send(self, verb, args, frame, facts):
            out.append(verb)
            return "no acknowledgement"
    hands_, buy = Hands(), lambda: asyncio.run(hands_.execute(CLICK, None))
    guard.begin("买耳机")
    assert "REFUSED" in buy().error
    guard.grant(guard.held())
    assert buy().error == "no acknowledgement" and out == ["click"]
    assert "REFUSED" in buy().error and out == ["click"]


def test_a_cough_before_it_goes_out_uses_nothing_up(monkeypatch):
    shop(monkeypatch, "イヤホン ¥100")
    out = []

    class Hands(Executor):
        async def send(self, verb, args, frame, facts):
            out.append(verb)
    hands_ = Hands()
    guard.begin("买耳机")
    asyncio.run(hands_.execute(CLICK, None))
    guard.grant(guard.held())
    n = iter([None, None, "REFUSED: voice resumed"])
    hands_.stopped = lambda: next(n, None)
    assert "voice" in asyncio.run(hands_.execute(CLICK, None)).error and not out
    assert asyncio.run(hands_.execute(CLICK, None)).ok and out == ["click"]


def test_a_button_is_judged_by_its_own_window(monkeypatch):
    """Gmail stood beside the notes that were in front: "送信" passed for a button in the notes."""
    monkeypatch.setattr(mac, "front_pid", lambda: 1)
    monkeypatch.setattr(mac, "snapshot", lambda pid, background=False: mac.Snapshot(front=pid, title={1: "メモ", 2: "ニュース"}[pid]))
    monkeypatch.setattr(mac, "app_name", lambda pid: {1: "メモ", 2: "Safari"}[pid])
    monkeypatch.setattr(mac, "attr", lambda el, name: "its window" if (el, name) == ("button", "AXWindow") else "受信トレイ - Gmail" if (el, name) == ("its window", "AXTitle") else None)
    assert mac.place() == "メモ  メモ" and mac.place("button", 2).startswith("受信トレイ - Gmail") and mac.place("button", 2).endswith("Safari")


@pytest.mark.parametrize("title,label", [("WhatsApp", "Send"), ("Telegram Web", "发送"), ("Other", "送信"), ("Other", "Send message"), ("Other", "Send (Enter)"), ("Other", "送信 送信")])
def test_send_on_a_page_whose_title_tells_us_nothing(monkeypatch, title, label):
    page = {"app": "com.apple.Safari", "place": title}
    monkeypatch.setattr(mac, "gather", lambda verb, points: {**page, "role": "AXButton", "label": label} if points else {**page, "focus_role": "AXButton", "field": label})
    for cmd in (CLICK, ActionCommand("press", {"keys": ["enter"]}, "press enter")):
        for said in ("跟小王说我到了，先不要发", "跟他说提交表单", "提交了吗？", "先不要提交", "看看提交按钮", "看看这个"):
            guard.begin(said)
            assert guard.NOT_TOLD in guard.refusal(cmd, None, {})
        guard.begin("发吧")
        assert guard.refusal(cmd, None, {}) is None


@pytest.mark.parametrize("field", [{"search": True}, {"secure": True}])
def test_enter_in_a_web_search_or_login_is_not_a_message(field):
    facts = {"app": "com.apple.Safari", "focus_role": "AXTextField", "activates": "送信", **field}
    assert not guard.sends("press", {"keys": ["enter"]}, facts)


@pytest.mark.parametrize("cmd", [CLICK, ActionCommand("press", {"keys": ["enter"]}, "press enter")])
@pytest.mark.parametrize("before,after,same", [
    ("耳机 ¥100 残り 09:58", "耳机 ¥100 残り 09:55|耳机 ¥100 残り 09:54", True),
    ("耳机 ¥100 10:01", "耳机 ¥100 10:00|耳机 ¥100 09:59", True),
    ("耳机 ¥100 残り 09:58", "耳机 ¥100 残り 09:55|相机 ¥9000 残り 09:54", False),  # another one, while it is looked at again
    ("耳机 ¥100 剩余 00:12:31", "耳机 ¥100 剩余 00:12:27", True),
    ("耳机 ¥100 残り 09:58", "耳机 ¥101 残り 09:55", False),
    ("のぞみ 19:30 → 22:00 ¥13,870", "のぞみ 19:28 → 21:58 ¥13,870", False),  # the list has moved on by one: no timer, it stands still
    ("のぞみ 19:30 発 ¥13,870", "のぞみ 21:00 発 ¥13,870", False),
    ("のぞみ 21:00 発 ¥13,870", "のぞみ 19:30 発 ¥13,870", False),
])
def test_the_clock_can_count_down_but_the_train_and_price_must_match(monkeypatch, cmd, before, after, same):
    page = shop(monkeypatch, before)
    page.update(focus_role="AXButton", focus="buy", field="購入する")
    guard.begin("买这个")
    assert guard.refusal(cmd, None, {})
    guard.grant(guard.held())
    page["line"], *later = after.split("|")
    monkeypatch.setattr(mac, "line_of", lambda facts: page["line"])
    monkeypatch.setattr(guard.time, "sleep", lambda s: page.update(line=later.pop(0)) if later else None)
    assert (guard.refusal(cmd, None, {}) is None) == same


def test_two_albums_are_two_places():
    assert mac.steady("受信トレイ (1,234)") == mac.steady("受信トレイ (1,235)")
    assert mac.steady("受信トレイ (3) - Gmail") == mac.steady("受信トレイ (12) - Gmail") and mac.steady("アルバム 3") != mac.steady("アルバム 4")


def test_a_field_under_a_panel_of_companion_is_clicked_with_the_mouse(monkeypatch):
    asked = []
    monkeypatch.setattr(fields, "_focus_field", lambda facts: asked.append(1) or True)
    facts = {"role": "AXTextArea", "element": object()}
    assert fields.press_instead_of_click(CLICK, facts) and asked == [1]
    scope.now().covered = True
    assert not fields.press_instead_of_click(CLICK, facts) and asked == [1]
    assert fields.press_instead_of_click(CLICK, facts)  # once


@pytest.mark.parametrize("app,words", [
    ("reminders", "在提醒事项里加一条，买牛奶和鸡蛋"), ("Safari", "搜一下附近哪里能买到 Switch"),
    ("finder", "把这个文件夹改名叫购买记录"), ("iWork.Numbers", "在表格里写上买书 3000"),
])
def test_typing_about_shopping_is_no_payment(monkeypatch, app, words):
    monkeypatch.setattr(mac, "gather", lambda *a: {"app": "com.apple." + app, "focus_role": "AXTextField", "focus": 1})
    monkeypatch.setattr(guard, "activates", lambda *a: "")
    guard.begin(words)
    assert guard.refusal(ActionCommand("press", {"keys": ["enter"]}, "press enter"), None, {}) is None


@pytest.mark.parametrize("words", ["先别，删掉那个文件", "先别…，删掉那个文件", "不要。 删除它", "删除，别，删掉那个文件"])
def test_a_negative_clause_applies_to_the_next_one(monkeypatch, words):
    monkeypatch.setattr(mac, "gather", lambda *a: dict(app="com.apple.Safari", role="AXButton", label="削除"))
    guard.begin(words)
    assert "delete" not in guard.orders(words) and guard.refusal(CLICK, None, {})
    guard.begin("删掉那个文件")
    assert guard.refusal(CLICK, None, {}) is None
    assert guard.orders("先别，发给他，删掉草稿") == {"delete"}
    for said in ("不，删掉那个", "不用，删掉吧", "没有，删了吧"):  # an answer, and then an order
        assert guard.orders(said) == {"delete"}
    assert guard.orders("先别，删掉那个，还是删吧") == {"delete"}


@pytest.mark.parametrize("place", ["WhatsApp", "Telegram Web"])
def test_enter_can_send_in_a_web_chat(monkeypatch, place):
    page = dict(app="com.apple.Safari", place=place, focus_role="AXTextArea", draft="我到了")
    monkeypatch.setattr(mac, "gather", lambda *a: dict(page))
    monkeypatch.setattr(fields, "in_search_box", lambda: False)
    enter = ActionCommand("press", {"keys": ["enter"]}, "press enter")
    guard.begin("跟小王说我到了，先不要发")
    assert guard.enter_sends() and guard.NOT_TOLD in guard.refusal(enter, None, {})
    guard.begin("发吧")
    assert guard.refusal(enter, None, {}) is None
    guard.begin("搜一下")
    page.update(focus_role="AXTextField", search=True)
    assert not guard.enter_sends() and guard.refusal(enter, None, {}) is None
