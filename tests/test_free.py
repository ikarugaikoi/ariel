"""Everything goes, except a short black list; and what is reported is what macOS says."""
import asyncio
import time

import pytest

from skydive_agent.actions import fields, guard, mac, scope, screens
from skydive_agent.actions.executor import NOT_ARRIVED, Executor
from skydive_agent.agent import brain, frames, free, steps
from skydive_agent.agent.brain import Turn
from skydive_agent.agent.free import FreeAgent
from skydive_agent.types import ActionCommand, ActionResult
from tests.fakes import BOX, BUTTON, Doing, agent, frame, ok, picture, runtime, tell


@pytest.mark.parametrize("facts,said,kind", [
    ({**BUTTON, "label": "立即支付"}, "帮我付了吧", "money"), ({**BUTTON, "label": "注文を確定する"}, "买这个", "money"),
    ({**BUTTON, "label": "ゴミ箱を空にする"}, "把废纸篓清空", "wipe"), ({**BUTTON, "label": "立即删除"}, "删了它", "wipe"),
    ({**BUTTON, "label": "删除"}, "把这个会话删掉", None), ({**BUTTON, "label": "删除"}, "看看这个会话", "delete"),
    ({**BUTTON, "label": "再起動"}, "看看更新", "leave"), ({**BUTTON, "label": "再起動"}, "重启电脑", "leave"), ({**BUTTON, "label": "システム終了…", "role": "AXMenuItem"}, "关机", "leave"),
    ({**BUTTON, "label": "送信", "owner": "jp.naver.line.mac"}, "跟小王说我到了", None), ({**BUTTON, "label": "送信", "owner": "jp.naver.line.mac"}, "给小王写一句我到了", "send"), ({**BUTTON, "label": "送信", "owner": "jp.naver.line.mac"}, "你回我妈一句，三号到家", None), ({**BUTTON, "label": "送信", "owner": "jp.naver.line.mac"}, "打开 LINE，回到小王那里", "send"), ({**BUTTON, "label": "送信", "owner": "jp.naver.line.mac"}, "跟小王说我到了，发出去", None),
    ({**BUTTON, "label": "送信", "owner": "jp.naver.line.mac"}, "跟小王说我到了，先别发", "send"), ({**BUTTON, "label": "送信", "owner": "com.anthropic.claudefordesktop"}, "跟 Claude 说我到了", None),
    ({**BUTTON, "label": "送信", "place": "受信トレイ - Gmail"}, "写封回信", "send"), ({**BUTTON, "label": "送信", "place": "Claude"}, "问问他", None),
    ({**BUTTON, "label": "打开"}, "打开它", None), ({**BUTTON, "label": "如何支付宝账单里删除一条很长很长的记录，这是一篇文章的标题，不是按钮，它只是碰巧写着这些字而已，点开来看看也没有什么关系的"}, "点开第一条", None),
])
def test_clicks_that_are_asked_about(facts, said, kind):
    found = guard.danger("click", {}, facts, said)
    assert (found and found[0]) == kind


def test_taking_out_and_writing_anew_is_never_asked_about():
    for keys in (["cmd", "a"], ["delete"], ["cmd", "x"], ["cmd", "z"], ["cmd", "delete"]):
        assert guard.danger("hotkey", {"keys": keys}, {**BOX, "app": "com.apple.finder" if keys == ["cmd", "delete"] else BOX["app"]}, "重写一遍") is None
    assert guard.danger("type", {"text": "x"}, BOX, "重写一遍") is None


def test_keys_that_are_asked_about():
    press = lambda keys, facts, said="看看": (guard.danger("press", {"keys": keys}, facts, said) or ("",))[0]  # noqa: E731
    assert press(["enter"], BOX) == "send" and press(["enter"], BOX, "发出去") == "" and press(["shift", "enter"], BOX) == ""
    assert press(["enter"], {**BOX, "app": "com.openai.codex"}) == ""
    assert press(["cmd", "shift", "delete"], {"app": "com.apple.finder"}) == "wipe" and press(["cmd", "shift", "q"], {}) == "leave"
    assert press(["enter"], {"app": "com.apple.Terminal", "draft": "$ rm -rf ~/x"}) == "wipe" and press(["enter"], {"app": "com.apple.Terminal", "draft": "$ ls"}) == ""


def test_what_ariel_never_does():
    assert isinstance(guard.danger("type", {"text": "x"}, {"secure": True}, "输入密码"), str)
    assert isinstance(guard.danger("click", {}, {**BUTTON, "owner": "com.apple.SecurityAgent", "label": "許可"}, "点允许"), str)
    assert isinstance(guard.danger("open_url", {"text": "file:///etc/passwd"}, {}, "打开"), str) and guard.danger("open_url", {"text": "https://example.com/a?b=1"}, {}, "打开") is None


def test_it_goes_on_until_the_model_is_done_and_remembers_it_all(tmp_path, monkeypatch):
    me, done = agent(tmp_path, monkeypatch, [("click", {"x": 500, "y": 900, "what": "输入框"}), ("type", {"text": "你是怎么修的？"})], "写好了。", "我刚写了一句问他的话。")
    first = asyncio.run(tell(me, "你问他是怎么改好的呀？"))
    assert done == ["click 500 900 # 输入框", 'type "你是怎么修的？"', 'say "写好了。"'] and first["message"] == "写好了。"
    asyncio.run(tell(me, "你干嘛了？"))
    now = me.brain.seen[-1]
    assert [t.role for t in now] == ["user", "assistant", "tool", "assistant", "user"] and "怎么改好" in now[0].text and now[-1].image
    assert not any(t.image for t in now[:-1])  # an old picture shows what is no longer there


def test_what_is_reported_is_what_happened(tmp_path, monkeypatch):
    async def execute(cmd, frame):
        scope.now().hit = ("按钮“送信”（这一行：小王）", None)
        return ActionResult(cmd, ok=cmd.verb != "type", elapsed_ms=1.0, error=None if cmd.verb != "type" else NOT_ARRIVED)
    me, _ = agent(tmp_path, monkeypatch, [("click", {"x": 1, "y": 2, "what": "按钮"})], [("type", {"text": "x"})], "没写进去。", execute=execute)
    asyncio.run(tell(me, "写个 x"))
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "点到的是按钮“送信”（这一行：小王）" in told[0] and "没有做成" in told[1] and "光标在一个输入框里" in told[1]


def test_one_yes_covers_the_whole_of_it(tmp_path, monkeypatch):
    done = []

    async def execute(cmd, frame):
        if cmd.verb == "click":
            scope.now().held = None if any(y.kind == "wipe" for y in scope.now().agreed) else guard.Held("wipe", "app", "删了就找不回来。可以吗？")
            if scope.now().held:
                return ActionResult(cmd, ok=False, elapsed_ms=1.0, error="REFUSED: x")
        done.append(cmd.raw)
        return ok(cmd)
    empty = ("click", {"x": 1, "y": 2, "what": "清倒废纸篓"})
    me, _ = agent(tmp_path, monkeypatch, [empty, ("click", {"x": 3, "y": 4, "what": "别的"})], [empty], [empty], "好了。", [empty], execute=execute)
    assert asyncio.run(tell(me, "把废纸篓清空"))["message"] == "删了就找不回来。可以吗？"  # the program asks, in its own words
    assert not [d for d in done if d.startswith("click")] and me.asked
    asyncio.run(tell(me, "可以"))
    assert len([d for d in done if d.startswith("click")]) == 3  # the step that waited, at once, and two more of its kind
    assert "他同意了" in next(t.text for t in reversed(me.turns) if t.role == "user")
    asyncio.run(tell(me, "再清一次废纸篓"))
    assert len([d for d in done if d.startswith("click")]) == 3  # another request: asked anew


def test_a_no_or_something_else_is_no_yes(tmp_path, monkeypatch):
    for said in ("不要", "先帮我打开日历"):
        me, _ = agent(tmp_path, monkeypatch, "好。")
        me.asked = (guard.Held("wipe", "app", "可以吗？"), time.monotonic(), ActionCommand("press", {"keys": ["x"]}, "press x"))
        asyncio.run(tell(me, said))
        assert not scope.now().agreed


def test_an_interrupted_step_leaves_a_conversation_that_can_go_on(tmp_path, monkeypatch):
    me, _ = agent(tmp_path, monkeypatch, "好。")
    me.turns = [Turn("user", "用户说：点那个"), Turn("assistant", calls=[{"id": "c1", "name": "click", "args": {}}, {"id": "c2", "name": "type", "args": {}}])]
    asyncio.run(tell(me, "算了"))
    assert [t.role for t in me.brain.seen[0]] == ["user", "assistant", "tool", "assistant", "user"] and [i for i, _ in me.brain.seen[0][2].results] == ["c1", "c2"]


def test_pictures_and_places_fit_each_model(tmp_path, monkeypatch):
    me, _ = agent(tmp_path, monkeypatch)
    assert me._command("click", {"x": 500, "y": 250, "what": "a"}, (1920, 1080))[0].args == {"x": 500, "y": 250}
    me.brain.claude = True
    assert me._command("click", {"x": 960, "y": 270, "what": "a"}, (1920, 1080))[0].args == {"x": 500, "y": 250}
    assert me._command("key", {"keys": "Cmd+ArrowUp"}, (1, 1))[0].raw == "hotkey cmd+up" and me._command("undo", {}, (1, 1))[0].raw == "hotkey cmd+z"
    assert me._command("scroll", {"x": 1, "y": 1, "direction": "up", "amount": 20000}, (1920, 1080))[0].args["dy"] == -20000


def test_a_model_that_does_not_answer_is_told_of(tmp_path, monkeypatch):
    me, done = agent(tmp_path, monkeypatch)

    async def broken(turns):
        raise RuntimeError("down")
    me.brain.ask = broken
    out = asyncio.run(tell(me, "打开设置"))
    assert out["status"] == "error" and done == ['say "本地模型没有回应。"']


def test_a_short_answer_is_heard_while_a_question_is_open(tmp_path, monkeypatch):
    me, _ = agent(tmp_path, monkeypatch, "写好了，要我发吗？", "好了。", "打开了。要改的话跟我说。")
    assert me.open_question() is None
    asyncio.run(tell(me, "写一句到了"))
    assert me.open_question() == "send"
    asyncio.run(tell(me, "发吧"))
    assert me.open_question() is None
    asyncio.run(tell(me, "打开设置"))
    assert me.open_question() == "front"
    me.told_at -= 100
    assert me.open_question() is None
    me.asked = (guard.Held("wipe", "app", "可以吗？"), time.monotonic(), ActionCommand("press", {"keys": ["x"]}, "press x"))
    assert me.open_question() == "wipe"


def test_several_keys_one_after_another(tmp_path, monkeypatch):
    me, done = agent(tmp_path, monkeypatch, [("key", {"keys": "3 8 * 2 + 7 enter"})], "好了。", [("key", {"keys": "cmd + shift + t"}), ("key", {"keys": "+"}), ("key", {"keys": "cmd++"})], "好了。")

    async def both():
        await tell(me, "算一下")
        assert done[:-1] == ["press 3", "press 8", 'type "*"', "press 2", 'type "+"', "press 7", "press enter"]
        await tell(me, "恢复标签页")
        assert done[-4:-1] == ["hotkey cmd+shift+t", 'type "+"', "hotkey cmd++"]
    asyncio.run(both())


def test_undo_goes_back_to_before_the_last_change(tmp_path, monkeypatch):
    """For the app a rewrite is two changes, taken out and written: one ⌘Z left the field empty."""
    past, now = [], ["牛乳"]

    async def execute(cmd, frame):
        if cmd.verb == "type":
            past.extend([now[0], ""] if cmd.args.get("replace") else [now[0]])
            now[0] = cmd.args["text"] if cmd.args.get("replace") else now[0] + cmd.args["text"]
        elif cmd.raw == "hotkey cmd+z" and past:
            now[0] = past.pop()
        return ok(cmd)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (None, now[0]))
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "\n卵"})], [("type", {"text": "全部重写", "replace": True})], [("undo", {})], [("undo", {})], "好了。", execute=execute)
    seen = []
    real = me._undo

    async def watched(step, cmd):
        out = await real(step, cmd)
        seen.append(now[0])
        return out
    me._undo = watched
    asyncio.run(tell(me, "加上鸡蛋，重写，再撤销两次"))
    assert seen == ["牛乳\n卵", "牛乳"]


def shown(monkeypatch, me, *shades):
    """What the screen looks like after each step."""
    left = list(shades)

    async def after(*a, **k):
        return frame(left.pop(0) if len(left) > 1 else left[0], (320, 180))
    monkeypatch.setattr(me.rt.eyes, "after", after)
    monkeypatch.setattr(me.rt.eyes, "answered", after)


def test_two_steps_in_turn_that_lead_nowhere_are_stopped(tmp_path, monkeypatch):
    """It marked the picture, then the recording, then the picture again, thirty times."""
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    one, two = ("click", {"x": 100, "y": 200, "what": "猫.jpg"}), ("click", {"x": 100, "y": 240, "what": "音声"})
    me, _ = agent(tmp_path, monkeypatch, *([[one], [two]] * 10), "没做成。", execute=execute)
    shown(monkeypatch, me, 10, 200, 10, 200, 10, 200)
    out = asyncio.run(tell(me, "都丢掉"))
    clicks = [d for d in done if d.startswith("click")]
    assert len(clicks) == 4 and out["status"] == "max_steps" and out["message"]


def test_three_clicks_are_three_clicks(tmp_path, monkeypatch):
    """ "点三下" became three and three and three, on a video that changed with each."""
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    three = ("click", {"x": 355, "y": 400, "what": "视频画面", "times": 3})
    me, _ = agent(tmp_path, monkeypatch, [three], [three], "点了三下。", [three], [("click", {"x": 355, "y": 401, "what": "视频画面", "times": 3})], [three], "点了六下。", execute=execute)
    shown(monkeypatch, me, *range(20, 200, 20))
    clicks = lambda: len([d for d in done if d.startswith("click")])  # noqa: E731

    async def two():
        await tell(me, "把视频画面点三下")
        assert clicks() == 3 and "已经点过 3 下" in str(me.turns)
        done.clear()
        await tell(me, "点三下，再点三下")  # said again, it is meant
        assert clicks() == 6
    asyncio.run(two())


def test_next_page_can_be_pressed_ten_times(tmp_path, monkeypatch):
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, *([[("click", {"x": 100, "y": 200, "what": "下一页"})]] * 10), "到了。", execute=execute)
    shown(monkeypatch, me, *range(20, 240, 20))
    assert asyncio.run(tell(me, "翻十页"))["status"] == "completed"
    assert len([d for d in done if d.startswith("click")]) == 10


@pytest.mark.parametrize("kind,said,yes", [("money", "可以，买吧", True), ("money", "买吧", True), ("money", "买那个包", False), ("wipe", "清空吧", True), ("send", "发吧", True), ("send", "发给小王", False),
                                           ("money", "算了", False), ("leave", "好的，重启吧", True), ("money", "はい、お願いします", True), ("wipe", "先别删", False), ("money", "嗯", False), ("wipe", "好，清空吧", True), ("leave", "可以，关机吧", True), ("money", "可以，把那个包也买了", False), ("money", "先等等", False)])
def test_what_counts_as_a_yes(kind, said, yes):
    assert guard.agrees(kind, said) is yes


def test_out_of_the_basket_is_no_loss():
    guard.begin("换成那个包")
    shop = {**BUTTON, "label": "削除", "owner": "com.apple.Safari", "app": "com.apple.Safari"}
    assert guard.danger("click", {}, {**shop, "place": "カート - ショップ Safari"}, "换成那个包") is None
    assert guard.danger("click", {}, {**shop, "place": "アルバム Safari"}, "看看相册")[0] == "delete"


@pytest.mark.parametrize("what,first,second,where,takes_second", [
    ("返信ボタン（矢印）", ("AXButton", "返信", ""), ("AXStaticText", "受信", ""), (508, 502), False),
    ("ファイル菜单", ("AXMenuBarItem", "編集", ""), ("AXMenuBarItem", "ファイル", ""), (470, 500), True),
    ("「図書館に本を返す」行的旗子图标", ("AXButton", "フラグ", "図書館に本を返す"), ("AXButton", "フラグ", "牛乳を買う"), (500, 458), False),
    ("「図書館に本を返す」行的旗子图标", ("AXButton", "削除", "図書館に本を返す"), ("AXButton", "フラグ", "図書館に本を返す"), (483, 500), True),
    ("全屏按钮", ("AXStaticText", "机械手表是怎么转起来的 01:08 1.0x 全屏 点赞 1.2万 投币 3021 收藏 8764 分享 评论 2 发一条友善的评论", ""), ("AXButton", "全屏", ""), (500, 432), True),
    ("猫", (None, "", ""), (None, "", ""), (500, 432), True),   # nothing known: as before
    ("編集ボタン", ("AXStaticText", "论文的会 火 29日 16:00 – 17:00 削除 編集 閉じる", "论文的会 削除 編集"), ("AXButton", "編集", ""), (700, 497), True),
    ("输入框", ("AXGroup", "プロンプト", ""), ("AXStaticText", "日志刷屏的问题也停了", ""), (500, 317), False),  # neither fits: no leap
    ("聊天输入框", ("AXStaticText", "桌面和所有窗口里的字" * 9, ""), ("AXTextArea", "プロンプト", ""), (500, 430), True),  # beside the window; the second look has the box
    ("输入框", ("AXTextArea", "プロンプト", ""), ("AXStaticText", "日志刷屏的问题也停了", ""), (500, 317), False),
])
def test_first_guess_or_second_look(monkeypatch, what, first, second, where, takes_second):
    from types import SimpleNamespace
    looks = []

    async def locate(image, what, x, y):
        looks.append(what)
        return [(where[0] - 8, where[1] - 8, where[0] + 8, where[1] + 8)]

    def top(x, y):
        role, label, line = first if (x, y) == (500, 500) else second
        return {"role": role, "label": label, "line": line}
    monkeypatch.setattr(mac, "top_at", top)
    me = SimpleNamespace(rt=SimpleNamespace(eyes=SimpleNamespace(latest=None)), brain=SimpleNamespace(locate=locate, edge=0), aimed=None)
    assert asyncio.run(FreeAgent._aim(me, b"", what, 500, 500)) == (where if takes_second else (500, 500))
    assert bool(looks) == (first[1] not in ("返信", "プロンプト") or first[0] == "AXGroup")  # a control by the right name needs no second look


def test_no_key_takes_over_the_one_before(monkeypatch):
    """⌘A, delete in the name of a file became ⌘A, ⌘⌫: the file was in the bin. After each shortcut ⌘ is let go of."""
    said = []

    class Hands(Doing):
        execute = Executor.execute

        async def send(self, verb, args, frame, facts):
            said.append("+".join(args["keys"]))
    monkeypatch.setattr(mac, "let_go", lambda: said.append("let go"))
    hands = Hands(None)

    async def both():
        for keys in (["cmd", "a"], ["delete"]):
            assert (await hands.execute(ActionCommand("hotkey" if len(keys) > 1 else "press", {"keys": keys}, "keys"), None)).ok
    asyncio.run(both())
    assert said == ["cmd+a", "let go", "delete"]


def test_a_click_with_a_key_held_down_lets_it_go(monkeypatch):
    Quartz = pytest.importorskip("Quartz")
    from tests.fakes import REAL
    said = []
    monkeypatch.setattr(Quartz, "CGEventPost", lambda tap, ev: said.append((Quartz.CGEventGetType(ev), Quartz.CGEventGetFlags(ev) & 0x1F0000, Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGEventSourceUserData))))
    monkeypatch.setattr(mac, "let_go", REAL["let_go"])
    REAL["click_with"]((5, 5), "cmd")
    assert [flags for _, flags, _ in said] == [0x100000] * 3 + [0] and {who for *_, who in said} == {mac.MARK}
    said.clear()
    REAL["tap_modifier"](["ctrl"])
    assert [flags for _, flags, _ in said] == [0x40000, 0]


def test_a_place_written_as_a_share_of_the_screen(tmp_path, monkeypatch):
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [("click", {"x": 0.148, "y": 0.207, "what": "显示器"})], "好了。", execute=execute)
    asyncio.run(tell(me, "打开显示器设置"))
    assert done[0].startswith("click 148 207 ")


def test_japanese_for_a_chinese_sentence_is_asked_about_once(tmp_path, monkeypatch):
    done = []

    async def execute(cmd, frame):
        done.append(cmd.args.get("text"))
        return ok(cmd)
    write = lambda text: ("type", {"text": text})  # noqa: E731
    me, _ = agent(tmp_path, monkeypatch, [write("植物に水を与える")], [write("给植物浇水")], "加好了。", [write("了解しました")], [write("了解しました")], "写好了。",
                  [write("ありがとうございます")], "写好了。", execute=execute)

    async def three():
        await tell(me, "加一条提醒，给植物浇水")
        assert done == ["给植物浇水", "加好了。"]
        done.clear()
        await tell(me, "回田中，说知道了")
        assert done == ["了解しました", "写好了。"]
        done.clear()
        await tell(me, "用日文写一句谢谢")
        assert done == ["ありがとうございます", "写好了。"]
    asyncio.run(three())


def test_what_the_app_gives_back_is_not_asked_about():
    cal = {**BUTTON, "label": "削除", "owner": "com.apple.iCal", "app": "com.apple.iCal"}
    assert guard.danger("click", {}, cal, "不对，是周四") is None
    assert guard.danger("click", {}, {**cal, "owner": "com.anthropic.claudefordesktop", "app": "com.anthropic.claudefordesktop"}, "看看这个")[0] == "delete"
    assert guard.danger("click", {}, {**cal, "label": "すぐに削除…", "owner": "com.apple.finder"}, "删掉")[0] == "wipe"


def test_nothing_is_typed_into_a_list(monkeypatch):
    """Return had closed the name of the file, not opened it: the new name went to the list of files, and "written" was said."""
    from types import SimpleNamespace
    guard.begin("改名叫买菜清单")
    say = lambda role: guard.refusal(SimpleNamespace(verb="type", args={"text": "买菜清单"}, raw="type"), None, {})  # noqa: E731
    for role, refused in (("AXOutline", True), ("AXTextField", False), ("AXTextArea", False), ("AXWebArea", False), ("AXTable", False)):
        monkeypatch.setattr(mac, "gather", lambda verb, points, r=role: {"app": "com.apple.finder", "focus": object(), "focus_role": r, "label": ""})
        assert bool(say(role)) == refused, role


def test_field_words_and_enter_in_one_step(tmp_path, monkeypatch):
    done, field = [], [None]

    async def execute(cmd, frame):
        done.append(cmd.raw.split(" #")[0])
        if cmd.verb == "click":
            field[0] = ""
        return ActionResult(cmd, ok=cmd.verb != "type" or cmd.args["text"] != "坏", elapsed_ms=1.0, error=NOT_ARRIVED if cmd.args.get("text") == "坏" else None)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (None, field[0]))
    monkeypatch.setattr(fields, "field_at", lambda x, y, frame: True)
    monkeypatch.setattr(fields, "typing_somewhere", lambda: field[0] is not None)
    monkeypatch.setattr(fields, "field_holds", lambda text, whole=False: text != "看不出")
    whole = lambda text: ("type", {"text": text, "x": 500, "y": 900, "into": "聊天框", "enter": True})  # noqa: E731
    me, _ = agent(tmp_path, monkeypatch, [whole("跑完了吗")], "问了。", [whole("坏")], "没写进去。", [("type", {"text": "先写着", "x": 500, "y": 900})], "写好了，没发。",
                  [whole("看不出"), ("key", {"keys": "enter"})], "还没发。", execute=execute)

    async def three():
        await tell(me, "问他跑完没有")
        assert done[:-1] == ["click 500 900", 'type "跑完了吗"', "press enter"]
        done.clear()
        await tell(me, "再写一句")
        assert done[:-1] == ["click 500 900", 'type "坏"']  # not arrived: nothing is sent
        done.clear()
        await tell(me, "先写着别发")
        assert done[:-1] == ["click 500 900", 'type "先写着"']
        done.clear()
        await tell(me, "发给他")  # nobody can see whether all of it is there: not sent, and the enter that came with it is not pressed either
        assert done[:-1] == ["click 500 900", 'type "看不出"']
    asyncio.run(three())
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "回车也按了" in told[0] and "没有做成" in told[1] and "回车" not in told[2]


def test_a_long_day_keeps_its_beginning(tmp_path, monkeypatch):
    """Cut at the front with every sentence, the whole conversation was read again each time."""
    monkeypatch.setattr(FreeAgent, "_state", lambda self: "最前面：Safari，窗口“很长的标题”")
    monkeypatch.setattr(FreeAgent, "MOST", 24_000)  # six requests of four turns each
    me, _ = agent(tmp_path, monkeypatch, *(x for n in range(14) for x in ([("click", {"x": 1, "y": n + 1, "what": f"第{n}个"})], f"好了{n}")))

    async def day():
        cuts, first = 0, None
        for n in range(14):
            await tell(me, f"第{n}句")
            now = me.turns[0].text
            cuts, first = cuts + (first is not None and now != first and now.split("用户说：")[-1] != first.split("用户说：")[-1]), now
            assert len([t for t in me.turns if t.role == "user"]) <= 7
        return cuts
    assert asyncio.run(day()) <= 3
    old = [t for t in me.turns[:-4] if t.role in ("user", "tool")]
    assert all("最前面" not in (t.text + "".join(r for _, r in t.results)) for t in old) and any("点到的是" in r or r.startswith("做了") for t in old for _, r in t.results)


def test_forty_sentences_later_it_still_knows(tmp_path, monkeypatch):
    """It counted to 24 and then forgot twelve, however short they were."""
    me, _ = agent(tmp_path, monkeypatch, *(f"好了{n}" for n in range(60)))

    async def day():
        for n in range(60):
            await tell(me, f"第{n}句")
    asyncio.run(day())
    assert me.turns[0].text.endswith("第0句") and len(me.turns) == 120


def chat_box(monkeypatch, role="AXTextArea", search=False, app="com.anthropic.claudefordesktop"):
    """The guard as it is, in front of a chat; what was really done comes back."""
    done = []

    async def execute(cmd, frame):
        if why := guard.refusal(cmd, frame, {}):
            return ActionResult(cmd, ok=False, elapsed_ms=1.0, error=why)
        done.append(cmd.raw.split(" #")[0])
        return ok(cmd)
    here = {"app": app, "owner": app, "focus": object(), "focus_role": role, "draft": "对。", "label": "", "place": "Claude"}
    monkeypatch.setattr(mac, "gather", lambda verb, points: {**here, **({"label": "メッセージを送信", "role": "AXButton"} if points and points[0][0] > 900 else {})})
    monkeypatch.setattr(guard, "activates", lambda facts, keys: "")
    monkeypatch.setattr(fields, "in_search_box", lambda: search)
    monkeypatch.setattr(fields, "field_at", lambda x, y, frame: True)
    monkeypatch.setattr(fields, "typing_somewhere", lambda: True)
    monkeypatch.setattr(fields, "field_holds", lambda text, whole=False: True)
    monkeypatch.setattr(mac, "typing_nowhere", lambda: False)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (None, ""))
    monkeypatch.setattr(free, "view", lambda: mac.Snapshot(((7, 70, (0, 0, 9, 9)),), 7, "Claude", "", "box", "对。"))
    return execute, done


REPLY = ("type", {"text": "对。", "x": 500, "y": 900, "enter": True})


@pytest.mark.parametrize("said,known,steps,sent", [
    ("对。", False, [REPLY], False), ("对。", True, [REPLY], True), ("嗯嗯。", False, [("type", {"text": "改吧，测过就装上", "enter": True})], False),
    ("可以。", False, [("key", {"keys": "enter"})], False), ("行。", False, [("key", {"keys": "cmd+enter"})], False), ("行。", False, [("click", {"x": 950, "y": 900, "what": "发送"})], False),
    ("发吧。", False, [("key", {"keys": "enter"})], True), ("发送。", False, [("click", {"x": 950, "y": 900, "what": "发送"})], True), ("回车。", False, [("key", {"keys": "enter"})], True),
    ("跟他说对", False, [REPLY], True), ("跟 Claude 说可以。", False, [REPLY], True), ("让 Claude 继续。", False, [REPLY], True), ("别发。", False, [("key", {"keys": "enter"})], False), ("好的。", False, [("key", {"keys": "shift+enter"})], True),
])
def test_a_noise_sends_nothing(tmp_path, monkeypatch, said, known, steps, sent):
    """0.16 seconds of something were heard as "对。", and Claude got it for the user's answer."""
    execute, done = chat_box(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, steps, "好了。", "好了。", execute=execute)
    me.rt.voice_known = known
    out = asyncio.run(tell(me, said))
    acted = [d for d in done if not d.startswith("say")]
    if sent:
        assert acted and out["message"] == "好了。"
        assert bool([d for d in acted if d in ("press enter", "hotkey cmd+enter") or d.startswith("click 950")]) == asyncio.run(me.brain.told_to_send(said)) or "shift" in str(steps)  # written is not sent
    else:
        assert not [d for d in acted if not d.startswith("click 500")] and len(me.brain.seen) == 1 and "没发" in out["message"] and said.strip("。") in out["message"]
        assert me.turns[-1].role == "assistant" and all(len(t.results) == len(steps) for t in me.turns if t.role == "tool")  # the talk can go on


def test_a_noise_agrees_to_nothing(tmp_path, monkeypatch):
    execute, done = chat_box(monkeypatch)
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.apple.finder", "owner": "com.apple.finder", "label": "ゴミ箱を空にする", "role": "AXButton", "place": "Finder"})
    empty = [("click", {"x": 500, "y": 500, "what": "清空"})]
    me, _ = agent(tmp_path, monkeypatch, empty, empty, "清空了。", execute=execute)

    async def two():
        me.rt.voice_known = False
        await tell(me, "呃。")
        assert me.asked
        await tell(me, "可以。")
        assert me.asked and not [d for d in done if d.startswith("click")]
        me.rt.voice_known = True
        await tell(me, "可以。")
        assert [d for d in done if d.startswith("click")]
    asyncio.run(two())


def test_a_noise_may_still_look_for_something(tmp_path, monkeypatch):
    execute, done = chat_box(monkeypatch, role="AXTextField", search=True, app="com.apple.Safari")
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "天气", "x": 500, "y": 50, "enter": True})], "搜了。", execute=execute)
    me.rt.voice_known = False
    assert asyncio.run(tell(me, "天气。"))["message"] == "搜了。" and "press enter" in done


def test_what_was_doubted_once_is_not_doubted_for_ever(tmp_path, monkeypatch):
    execute, done = chat_box(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, [REPLY], [REPLY], "发了。", [REPLY], "发了。", execute=execute)

    async def three():
        me.rt.voice_known = False
        await tell(me, "对。")
        assert "press enter" not in done
        me.rt.voice_known = True
        assert (await tell(me, "我刚才说的是对，发给他"))["message"] == "发了。" and "press enter" in done
        done.clear()
        me.rt.voice_known = False  # typed, not said
        assert (await tell(me, "对，发。", source="text"))["message"] == "发了。" and "press enter" in done
    asyncio.run(three())


def test_what_is_not_meant_for_it_is_left_alone(tmp_path, monkeypatch):
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, "…", "…（听着像你在感叹）", execute=execute)
    out = [asyncio.run(tell(me, "我操，怎么这么贵"))["message"] for _ in range(2)]
    assert not done and out == ["", ""] and me.open_question() is None


def test_a_modifier_alone():
    from types import SimpleNamespace as N
    assert mac.only_modifiers(N(verb="press", args={"keys": ["Control"]})) == ["ctrl"]
    assert mac.only_modifiers(N(verb="hotkey", args={"keys": ["cmd", "a"]})) == [] and mac.only_modifiers(N(verb="type", args={"text": "x"})) == []


def test_whose_log_is_your_log(tmp_path, monkeypatch):
    """“让他去看一下你的日志” went out as “看一下你的日志”: the other one looked at its own. “他是谁？你是谁？”"""
    done = []

    async def execute(cmd, frame):
        done.append(cmd.args.get("text"))
        return ok(cmd)
    write = lambda text: ("type", {"text": text})  # noqa: E731
    me, _ = agent(tmp_path, monkeypatch, [write("看一下你的日志")], [write("看一下 Ariel 的日志")], "说了。", [write("你的代码有问题")], [write("你的代码有问题")], "说了。", [write("你的论文我看了")], "写了。", execute=execute)

    async def three():
        await tell(me, "跟他讲，让他去看一下你的日志")
        assert done == ["看一下 Ariel 的日志", "说了。"]
        done.clear()
        await tell(me, "告诉他，你的代码有问题")
        assert done == ["你的代码有问题", "说了。"]
        done.clear()
        await tell(me, "写一句，你的论文我看了")  # nobody to pass it on to: as it was said
        assert done == ["你的论文我看了", "写了。"]
    asyncio.run(three())


def test_the_users_own_characters():
    from skydive_agent.agent.steps import _written_otherwise as w
    assert w("組会", "周五加个会，叫组会") == ("組会", "组会")
    assert w("论文", "叫论文") is None and w("会議は三時です", "跟他说会议改到三点") is None or w("会議は三時です", "跟他说会议改到三点") == ("会議", "会议")
    assert w("東京", "搜东京塔") == ("東京", "东京") and w("ok", "ok") is None


def test_a_height_in_pixels(monkeypatch):
    from types import SimpleNamespace
    looks = []

    async def locate(image, what, x, y):
        looks.append(what)
        return []

    def top(x, y):
        return {"role": "AXTextArea", "label": "プロンプト", "line": "", "inherited": True} if 820 < y < 865 else {"role": "AXStaticText", "label": "桌面" * 60, "line": ""}
    monkeypatch.setattr(mac, "top_at", top)
    me = SimpleNamespace(rt=SimpleNamespace(eyes=SimpleNamespace(latest=SimpleNamespace(height=1080, width=1920, display_id=None))), brain=SimpleNamespace(locate=locate, edge=0), aimed=None)
    for look in (True, False):
        assert [round(v) for v in asyncio.run(FreeAgent._aim(me, b"", "输入框", 560, 913, look))] == [560, 845] and not looks
    assert asyncio.run(FreeAgent._aim(me, b"", "输入框", 560, 842)) == (560, 842) and not looks


def test_eyes_go_to_another_screen(tmp_path, monkeypatch):
    from skydive_agent.actions import screens
    monkeypatch.setattr(screens, "displays", lambda: {5: (0, 0, 1920, 1080), 3: (1920, -278, 1080, 1920), 9: (565, 1080, 960, 720)})
    monkeypatch.setattr(screens, "open_on", lambda d, all_: {3: ["Safari", "LINE"]}.get(d, []))
    monkeypatch.setattr(screens, "current", 5)
    went = []

    async def look_at(d):
        went.append(d)
        screens.current = d
        return True
    me, _ = agent(tmp_path, monkeypatch, [("look_at_screen", {"which": "右边"})], [("look_at_screen", {"which": "上面"})], "右边开着 Safari。")
    me.rt.look_at = look_at
    asyncio.run(tell(me, "看看右边那块屏幕上是什么"))
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert went == [3] and "右边的屏幕：Safari、LINE" in me.turns[0].text and "下面的屏幕：没有窗口" in me.turns[0].text
    assert "现在看的是右边" in told[0] and "用户眼前什么都没变" in told[0] and "没有屏幕" in told[1]


@pytest.mark.parametrize("said,kinds", [("先别发，改完再发", {"send"}), ("发给他，算了，别发", set()), ("告诉我他写了什么", set()), ("不要关机", set()), ("关机", {"leave"}), ("他回了吗", set()), ("Don't send this", set()),
                                        ("send it", {"send"}), ("没发成功，再发一遍", {"send"}), ("问他删了没有", {"send"}), ("问他明天几点来", {"send"}), ("他问我几点", set()), ("有个问题", set()), ("不要再发", set()), ("输入“发送”两个字", set()), ("写好，等我确认后再发", set()), ("写好先别发", set()), ("不用删，关机吧", {"leave"}), ("田中さんに送って", {"send"}), ("谁还没回我？", set())])
def test_what_was_ordered(said, kinds):
    assert guard.orders(said) & {"send", "delete", "leave"} == kinds


def test_the_keyboard_is_held_to_the_same_list():
    web = {"app": "com.apple.Safari", "owner": "com.apple.Safari", "place": "ご注文の確認 Safari", "label": ""}
    d = lambda keys, more, said="看看": guard.danger("press" if len(keys) == 1 else "hotkey", {"keys": keys}, {**web, **more}, said)  # noqa: E731
    assert d(["enter"], {"focus_role": "AXButton", "activates": "注文を確定する"})[0] == "money" and d(["space"], {"focus_role": "AXButton", "activates": "购买"})[0] == "money"
    assert d(["enter"], {"activates": "ゴミ箱を空にする", "app": "com.apple.finder"})[0] == "wipe" and d(["enter"], {"activates": "OK"}) is None and d(["tab"], {"activates": "购买"}) is None
    finder = {"app": "com.apple.finder"}
    for keys in (["cmd", "alt", "delete"], ["meta", "opt", "backspace"], ["super", "shift", "delete"], ["command", "option", "forwarddelete"]):
        assert d(keys, finder)[0] == "wipe", keys
    assert d(["meta", "delete"], finder) is None
    term = {"app": "com.apple.Terminal", "focus_role": "AXTextArea"}
    long = "rm -rf " + " ".join(f"file{n}" for n in range(200))
    assert d(["enter"], {**term, "draft": "sam$ " + long, "typed": long})[0] == "wipe" and d(["enter"], {**term, "draft": None, "typed": ""})[0] == "wipe" and d(["ctrl", "m"], {**term, "draft": "x", "typed": "sudo ls"})[0] == "wipe"
    assert d(["enter"], {**term, "draft": "sam$ ls", "typed": "ls"}) is None
    assert guard.danger("type", {"text": "cd x\nrm -rf y"}, term, "看看")[0] == "wipe"
    secure = {"secure": True}
    assert isinstance(d(["a"], secure), str) and isinstance(d(["cmd", "v"], secure), str) and d(["tab"], secure) is None and d(["enter"], secure) is None


def test_a_yes_is_for_one_thing():
    pay = guard.Held("money", "safari", "?", "購入する", "店a")
    assert pay.covers(guard.Held("money", "safari", "?", "注文を確定する", "店a")) and not pay.covers(guard.Held("money", "safari", "?", "購入する", "店b"))
    assert not pay.covers(guard.Held("wipe", "safari", "?", "購入する", "店a")) and not pay.covers(guard.Held("money", "chrome", "?", "購入する", "店a"))


def test_called_off_is_called_off(tmp_path, monkeypatch):
    me, _ = agent(tmp_path, monkeypatch, "好")
    me.told_at = time.monotonic()
    me.asked = (guard.Held("money", "safari", "要点「购买」，可以吗？"), time.monotonic(), None)
    assert me.open_question() == "money"
    me.rt.free = me
    me.rt.call_off()
    assert me.asked is None and me.open_question() is None


def test_nothing_follows_what_was_not_done(tmp_path, monkeypatch):
    """The words did not arrive, the enter behind them was pressed all the same: the old draft went out."""
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw.split(" #")[0])
        return ActionResult(cmd, ok=cmd.verb != "type", elapsed_ms=1.0, error=None if cmd.verb != "type" else NOT_ARRIVED)
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "新的话"}), ("key", {"keys": "enter"})], "没写进去。", [("open_app", {"name": "Safari"}), ("click", {"x": 5, "y": 5, "what": "x"})], "打开了。", execute=execute)

    async def two():
        await tell(me, "改成新的话发出去")
        assert done[:-1] == ['type "新的话"']
        done.clear()
        await tell(me, "打开 Safari 点那个")
        assert done[:-1] == ['open_app "Safari"']  # the place was read off the screen before
    asyncio.run(two())


def test_half_of_it_is_not_all_of_it(monkeypatch):
    now = ["明天的会改到三点"]
    monkeypatch.setattr(fields, "field_text", lambda facts: now[0])
    long = "明天的会改到三点，地点在二楼的大会议室，请带上论文的初稿和上次的记录。"
    assert fields.arrived(long, {"value": ""}) is False
    now[0] = long.replace("，", ",")
    assert fields.arrived(long, {"value": ""}) is True
    now[0] = "好的…"
    assert fields.arrived("好的...", {"value": ""}) is True


def test_a_sum_goes_into_a_keypad_key_by_key(tmp_path, monkeypatch):
    done, field = [], [None]

    async def execute(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (None, field[0]))
    monkeypatch.setattr(mac, "keypad", lambda: field[0] is None)
    monkeypatch.setattr(fields, "field_holds", lambda text, whole=False: True)
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "56×7.8", "enter": True})], "算好了。", [("type", {"text": "56*78", "enter": True})], "写好了。", execute=execute)

    async def two():
        await tell(me, "算一下")
        assert done[:-1] == ["press 5", "press 6", 'type "*"', "press 7", 'type "."', "press 8", "press enter"]
        done.clear()
        field[0] = ""  # in a real field it is text
        await tell(me, "写进表格")
        assert done[:-1] == ['type "56*78"', "press enter"]
    asyncio.run(two())


def test_the_fence_of_a_test(monkeypatch):
    from types import SimpleNamespace as N
    guard.begin("点一下")
    monkeypatch.setattr(guard, "fence", "com.google.Chrome")
    ask = lambda verb, owner, **args: guard.refusal(N(verb=verb, args=args, raw=verb), None, {})  # noqa: E731
    for owner, held in (("com.google.Chrome", False), ("com.microsoft.VSCode", True)):
        monkeypatch.setattr(mac, "gather", lambda verb, points, o=owner: {"app": o, "owner": o, "label": "x", "role": "AXButton", "focus": object(), "focus_role": "AXTextField"})
        assert bool(ask("click", owner, x=1, y=1)) == held and bool(ask("type", owner, text="a")) == held and bool(ask("press", owner, keys=["enter"])) == held
    assert ask("open_app", "", text="Mail") and ask("open_url", "", text="example.jp")


def test_the_window_in_front_is_on_another_screen(monkeypatch):
    from skydive_agent.actions import screens
    monkeypatch.setattr(screens, "displays", lambda: {5: (0, 0, 1920, 1080), 3: (1920, -278, 1080, 1920)})
    monkeypatch.setattr(screens, "current", 5)
    monkeypatch.setattr(screens, "front_window", lambda: (42, 7, 3))
    assert screens.elsewhere() == "右边"
    monkeypatch.setattr(screens, "front_window", lambda: (42, 7, 5))
    assert screens.elsewhere() == ""


def test_a_video_is_not_the_song_in_another_app(tmp_path, monkeypatch):
    """"把视频放一下" started the song that was paused in Music."""
    from skydive_agent.actions import media
    asked = []
    monkeypatch.setattr(media, "look", lambda: media.Media("com.apple.Music", "ある曲", False))
    monkeypatch.setattr(media, "set_playing", lambda on: asked.append(on) or media.Media("com.apple.Music", "ある曲", on))
    monkeypatch.setattr(media, "in_view", lambda m: False)
    monkeypatch.setattr(media, "_name", lambda bundle: "ミュージック")
    me, _ = agent(tmp_path, monkeypatch, [("play_video", {"playing": True})], "放不了。", [("play_video", {"playing": True})], [("play_video", {"playing": True})], "放了。", [("play_video", {"playing": True})], "没放。")

    async def three():
        await tell(me, "把视频放一下")
        assert asked == []
        await tell(me, "放音乐")
        assert asked == [True]
        monkeypatch.setattr(guard, "fence", "com.google.Chrome")
        await tell(me, "放音乐")
        assert asked == [True]  # in a test, never
    asyncio.run(three())


def test_editing_is_not_running_a_command():
    d = lambda keys, facts: guard.danger("press" if len(keys) == 1 else "hotkey", {"keys": keys}, {"label": "", "focus_role": "AXTextArea", **facts}, "看看")  # noqa: E731
    code = {"app": "com.microsoft.VSCode", "field": "editor"}
    assert d(["enter"], {**code, "draft": "rm -rf build\n"}) is None and d(["enter"], {**code, "draft": None}) is None
    assert d(["enter"], {**code, "field": "Terminal 1, zsh", "draft": "sam % rm -rf build"})[0] == "wipe"
    shell = {"app": "com.apple.Terminal"}
    assert d(["enter"], {**shell, "draft": "sam@mac ~ % rm -rf old\nkit@mac ~ % ls"}) is None
    assert d(["enter"], {**shell, "draft": "sam@mac ~ % ls\nkit@mac ~ % sudo rm -rf " + "x" * 900})[0] == "wipe"


def test_mail_and_chat():
    d = lambda keys, facts: guard.danger("press" if len(keys) == 1 else "hotkey", {"keys": keys}, {"label": "", "focus_role": "AXTextArea", "draft": "写好的字", **facts}, "看看")  # noqa: E731
    assert d(["enter"], {"app": "com.apple.mail"}) is None and d(["cmd", "shift", "d"], {"app": "com.apple.mail"})[0] == "send"
    assert d(["enter"], {"app": "com.apple.Safari", "place": "general - Slack"})[0] == "send" and d(["enter"], {"app": "com.apple.Safari", "place": "受信トレイ - Gmail"}) is None
    assert d(["cmd", "enter"], {"app": "com.apple.Safari", "place": "受信トレイ - Gmail"})[0] == "send" and d(["shift", "enter"], {"app": "jp.naver.line.mac"}) is None


def test_looking_is_not_doing():
    b = {**BUTTON, "owner": "com.apple.Safari", "app": "com.apple.Safari", "place": "店"}
    ask = lambda verb, more: guard.danger(verb, {}, {**b, **more}, "看看")  # noqa: E731
    assert ask("right_click", {"label": "削除"}) is None and ask("click", {"label": "Subscribe"}) is None and ask("click", {"label": "Checkout", "role": "AXLink"}) is None
    assert ask("click", {"label": "購入する", "role": "AXLink"}) is None and ask("click", {"label": "注文を確定する", "role": "AXLink"})[0] == "money"
    assert ask("click", {"label": "注文を確定する 合計 ¥3,980 お届け予定日 12月31日 お支払い方法 Visa 6411 お届け先 東京都 " * 2})[0] == "money"
    mail = {"owner": "com.apple.mail", "app": "com.apple.mail", "label": "返信"}
    assert ask("click", {**mail, "nothing_written": True}) is None


def test_a_yes_is_used_up_by_doing_not_by_looking(monkeypatch):
    from types import SimpleNamespace as N
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "s", "owner": "s", "label": "注文を確定する", "role": "AXButton", "place": "店"})
    guard.begin("下单")
    pay = lambda: guard.refusal(N(verb="click", args={"x": 1, "y": 1}, raw="click"), None, {})  # noqa: E731
    assert pay() and (held := guard.held()).kind == "money"
    guard.grant(held)
    assert pay() is None and pay() is None  # looked at twice before the click goes out
    guard.spent_yes()
    assert pay()  # paid once: the next one is asked about


def test_undo_stops_where_the_user_goes_elsewhere(tmp_path, monkeypatch):
    """⌘Z was pressed on in the other note."""
    done, now = [], ["甲", "旧的"]

    async def execute(cmd, frame):
        done.append(cmd.raw)
        if cmd.verb == "type":
            now[1] = cmd.args["text"]
        elif cmd.raw == "hotkey cmd+z":
            now[:] = ["乙", "用户自己的文章"]
        return ok(cmd)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (now[0], now[1]))
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "新的", "replace": True})], "写了。", [("undo", {})], "撤销了。", execute=execute)

    async def two():
        await tell(me, "改成新的")
        await tell(me, "撤销")
    asyncio.run(two())
    assert done.count("hotkey cmd+z") == 1


def test_a_hum_does_not_make_it_louder_twice(tmp_path, monkeypatch):
    """The volume was changed by the model's word, and nobody noted that something had been done: the sentence came again."""
    from skydive_agent.actions import media
    monkeypatch.setattr(media, "volume", lambda to=None, by=None, mute=None: (40, 45, False))
    me, _ = agent(tmp_path, monkeypatch, [("volume", {"by": 5})], "大了一点。")
    begun = []
    me.rt.voice_begun = lambda: begun.append(1)
    asyncio.run(tell(me, "把音量加五格"))
    assert begun == [1]


def test_undo_in_another_window_is_an_ordinary_undo(tmp_path, monkeypatch):
    done, now = [], ["甲窗口", "旧的"]

    async def execute(cmd, frame):
        done.append(cmd.raw)
        if cmd.verb == "type":
            now[1] = cmd.args["text"]
        return ok(cmd)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (now[0], now[1]))
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "新的", "replace": True})], "写了。", [("undo", {})], "撤销了。", execute=execute)

    async def two():
        await tell(me, "改成新的")
        now[:] = ["乙窗口", "用户自己的文章"]
        done.clear()
        await tell(me, "撤销")
        assert done[:-1] == ["hotkey cmd+z"]
    asyncio.run(two())


def test_a_yes_does_it_at_once(tmp_path, monkeypatch):
    done, there = [], ["注文を確定する"]

    async def execute(cmd, frame):
        if cmd.verb == "click":
            held = guard.Held("money", "店", "要点「注文を確定する」，这会花钱。可以吗？", there[0], "店")
            if not any(y.covers(held) for y in scope.now().agreed):
                scope.now().held = held
                return ActionResult(cmd, ok=False, elapsed_ms=1.0, error="REFUSED: x")
        done.append(cmd.raw.split(" #")[0])
        return ok(cmd)
    buy = ("click", {"x": 100, "y": 200, "what": "下单"})
    me, llm = agent(tmp_path, monkeypatch, [buy], "下单好了。", [buy], "不下了。", execute=execute)

    async def both():
        assert (await tell(me, "结账"))["message"].endswith("可以吗？") and "click 100 200" not in done
        out = await tell(me, "可以，买吧")
        assert done.count("click 100 200") == 1 and out["total_steps"] == 1  # one look, to see what came of it
        assert "已经做了" in next(t.text for t in reversed(me.turns) if t.role == "user")
        await tell(me, "再来一单")
        await tell(me, "算了")
        assert done.count("click 100 200") == 1
    asyncio.run(both())


def test_undo_takes_back_all_of_what_was_asked_for(tmp_path, monkeypatch):
    """One line had been added in two steps; "撤销" took back the second only."""
    past, now = [], ["甲\n乙"]

    async def execute(cmd, frame):
        if cmd.verb == "type":
            past.append(now[0])
            now[0] = cmd.args["text"] if cmd.args.get("replace") else now[0] + cmd.args["text"]
        elif cmd.raw == "hotkey cmd+z" and past:
            now[0] = past.pop()
        return ok(cmd)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (None, now[0]))
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "丙"})], [("type", {"text": "甲\n乙\n丙", "replace": True})], "加好了。", [("undo", {})], "撤销了。",
                  [("type", {"text": "\n丁"})], [("type", {"text": "\n戊"})], [("undo", {})], "好了。", execute=execute)

    async def three():
        await tell(me, "最后加一行丙")
        await tell(me, "撤销")
        assert now[0] == "甲\n乙"
        await tell(me, "加丁和戊")  # within one request Ariel takes back its own last step
        assert now[0] == "甲\n乙\n丁"
    asyncio.run(three())


def test_the_rest_of_a_yes_is_a_yes_too(tmp_path, monkeypatch):
    """ "可以……买吧": the second half came before the step had gone out, and the same question was asked again."""
    done = []

    async def execute(cmd, frame):
        if cmd.verb == "click":
            await asyncio.sleep(.1)
        done.append(cmd.verb)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, "买好了。", execute=execute)
    held = guard.Held("money", "店", "要点「購入する」，这会花钱。可以吗？", "購入する", "店")

    async def both(reason):
        me.asked = held, time.monotonic(), ActionCommand("click", {"x": 1, "y": 1}, "click 1 1")
        await me.rt.submit_text("可以", wait=False)
        await asyncio.sleep(.05)
        await me.rt.stop_current(reason)
        return me.asked
    assert asyncio.run(both("superseded_by_new_input"))[0] is held and done == []
    for reason in ("user_esc", "live_stop", "dictation", "not_the_user", "another_model"):
        assert asyncio.run(both(reason)) is None, reason


def test_an_empty_answer_leaves_no_empty_message(tmp_path, monkeypatch):
    """Claude refuses every later question when there is one in the talk."""
    me, _ = agent(tmp_path, monkeypatch, "", "", "")
    asyncio.run(tell(me, "保存"))
    assert all(t.text or t.calls or t.results for t in me.turns) and me.turns[-1].text


def test_an_empty_answer_is_not_the_end(tmp_path, monkeypatch):
    done = []

    async def execute(cmd, frame):
        done.append(cmd.raw.split(" #")[0])
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, "", [("click", {"x": 1, "y": 2, "what": "保存"})], "好了。", "", "", "", execute=execute)
    assert asyncio.run(tell(me, "保存"))["message"] == "好了。" and "click 1 2" in done
    assert asyncio.run(tell(me, "保存"))["message"]  # three times nothing: it says so


def test_the_volume_is_told_as_it_is(tmp_path, monkeypatch):
    from skydive_agent.actions import media
    level = [44]

    def volume(to=None, by=None, mute=None):
        was, level[0] = level[0], round(to if to is not None else level[0] + (by or 0))
        return was, level[0], bool(mute)
    monkeypatch.setattr(media, "volume", volume)
    me, _ = agent(tmp_path, monkeypatch, [("volume", {"by": -12})], "小了。", [("volume", {"to": 30})], "三十了。", [("volume", {"to": 90})], "没动。")

    async def three():
        await tell(me, "声音关小点")
        await tell(me, "调到三十")
        monkeypatch.setattr(guard, "fence", "com.google.Chrome")
        await tell(me, "大点声")
    asyncio.run(three())
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "原来 44，现在 32" in told[0] and "原来 32，现在 30" in told[1] and "不能动音量" in told[2] and level == [30]


def test_what_stands_there_is_no_choice_of_words(tmp_path, monkeypatch):
    done, field = [], ["論文メモ\n図2を直す"]

    async def execute(cmd, frame):
        done.append(cmd.args.get("text"))
        return ok(cmd)
    monkeypatch.setattr(steps, "_in_the_field", lambda: (None, field[0]))
    whole = "論文メモ\n図2を直す\n参考文献要统一格式"
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": whole, "replace": True})], "加好了。", [("type", {"text": "新幹線のメモ"})], "搜了。", execute=execute)

    async def two():
        await tell(me, "在论文备忘录最后加一行，参考文献要统一格式")
        assert done == [whole, "加好了。"]
        done.clear()
        field[0] = ""
        monkeypatch.setattr(fields, "in_search_box", lambda: True)
        await tell(me, "搜一下新干线那条")
        assert done == ["新幹線のメモ", "搜了。"]
    asyncio.run(two())


def test_nothing_happened_is_said(tmp_path, monkeypatch):
    me, _ = agent(tmp_path, monkeypatch, [("key", {"keys": "cmd+shift+d"})], "没反应。", [("key", {"keys": "cmd+shift+d"})], "存好了。")
    me.rt.eyes.latest = frame(10, (320, 180))
    shown(monkeypatch, me, 10, 200)
    asyncio.run(tell(me, "存到稍后阅读"))
    me.rt.eyes.latest = frame(10, (320, 180))
    asyncio.run(tell(me, "再试一次"))
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "什么都没有变" in told[0] and "什么都没有变" not in told[1]


def test_three_switches_and_the_one_that_is_meant(monkeypatch):
    """The second look found the switches of LINE, Mail and Discord; the guess was on the word LINE beside the first, and it clicked the word nine times."""
    from types import SimpleNamespace
    rows = {173: "LINEの通知", 208: "メールの通知", 243: "Discordの通知"}

    async def locate(image, what, x, y):
        return [(852, y0 - 11, 872, y0 + 11) for y0 in rows]

    def top(x, y):
        near = min(rows, key=lambda r: abs(r - y))
        return {"role": "AXCheckBox", "label": rows[near], "line": rows[near][:-3]} if abs(near - y) <= 11 else {"role": "AXStaticText", "label": "LINE", "line": ""}
    monkeypatch.setattr(mac, "top_at", top)
    me = SimpleNamespace(rt=SimpleNamespace(eyes=SimpleNamespace(latest=None)), brain=SimpleNamespace(locate=locate, edge=0), aimed=None)
    assert asyncio.run(FreeAgent._aim(me, b"", "LINE 行的开关", 862, 155)) == (862, 173)


def test_the_same_key_by_another_name(tmp_path, monkeypatch):
    """▶ was pressed, the picture was late, it was pressed again: paused, and "it plays" was said."""
    names = ["按钮“播放”", "按钮“暂停”"]

    async def execute(cmd, frame):
        if cmd.verb == "click":
            scope.now().hit = (names.pop(0), None)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [("click", {"x": 137, "y": 610, "what": "播放键"})], [("click", {"x": 137, "y": 610, "what": "播放键"})], "又停了。", execute=execute)
    asyncio.run(tell(me, "放一下"))
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "上一次" not in told[0] and "上一次点的时候叫按钮“播放”" in told[1]


def test_what_fails_twice_the_same_way_is_not_done_again(tmp_path, monkeypatch):
    """Click, type, click, type, twelve steps, while something moved on the screen all the time."""
    done, n = [], [0]

    async def execute(cmd, frame):
        done.append(cmd.verb)
        return ActionResult(cmd, ok=cmd.verb != "type", elapsed_ms=1.0, error=None if cmd.verb != "type" else NOT_ARRIVED)
    monkeypatch.setattr(frames, "alike", lambda one, other: False)
    click, write = ("click", {"x": 500, "y": 900, "what": "输入框"}), ("type", {"text": "暂时不需要。"})
    me, _ = agent(tmp_path, monkeypatch, [click, write], [click], [write], [click], [write], "字打不进去，试了两次，没有写。", execute=execute)
    out = asyncio.run(tell(me, "跟他说暂时不需要"))
    assert done.count("type") == 2 and out["message"] == "字打不进去，试了两次，没有写。"
    told = [r for t in me.turns if t.role == "tool" for _, r in t.results]
    assert "连着两次都这样了" in "".join(told) and "没有做：这一步连着两次" in told[-1]


def test_another_way_of_failing_or_a_success_in_between_is_no_repetition(tmp_path, monkeypatch):
    done, errors = [], iter(["a", "b", "a", None, "a", "a"])

    async def execute(cmd, frame):
        if cmd.verb == "say":
            return ok(cmd)
        done.append(cmd.verb)
        why = next(errors)
        return ActionResult(cmd, ok=why is None, elapsed_ms=1.0, error=why)
    monkeypatch.setattr(frames, "alike", lambda one, other: False)
    write = ("type", {"text": "好"})
    me, _ = agent(tmp_path, monkeypatch, *[[write]] * 6, "好了。", execute=execute)
    asyncio.run(tell(me, "写个好"))
    assert done == ["type"] * 6


def test_who_you_is_stands_right_behind_what_was_said_and_only_there(tmp_path, monkeypatch):
    """The rule at the top was not heeded: of 30 messages about Ariel 28 told the other one that it was about them."""
    from skydive_agent.agent.brain import PASS_ON
    me, _ = agent(tmp_path, monkeypatch, "写好了。", "好。", "好。")

    async def three():
        for said in ("跟他说你老听错", "打开备忘录", "你好"):
            await tell(me, said)
            sent.append([t.text for t in me.turns if t.role == "user"])
    sent = []
    asyncio.run(three())
    assert sent[0][-1].endswith("跟他说你老听错" + PASS_ON) and sent[1][-1].endswith("打开备忘录")
    assert sent[2][-1].endswith(PASS_ON) and not any(PASS_ON in t for t in sent[2][:-1])  # in what is remembered only the words themselves
