"""What is an order to send. What has to be understood is asked of the model; how well it does, on 1,000 sentences as people say them,
is measured apart (it needs the model). Here: what is so plain that nobody is asked, and what is done
with the answer."""
import asyncio

import pytest

from skydive_agent.actions import guard, mac
from skydive_agent.actions.guard import orders
from skydive_agent.agent.brain import Brain
from skydive_agent.config import LLMConfig
from skydive_agent.llm.client import LLM
from skydive_agent.sending import speaks_of_sending, surely
from tests.fakes import agent, tell
from tests.test_free import chat_box


@pytest.mark.parametrize("said", ["发", "发吧。", "发出去", "好，发吧", "可以，发送", "嗯嗯，那就发出去吧。", "发给他吧", "按一下发送", "按回车", "回车", "送って", "送信してください", "send it", "OK, send it.", "press enter"])
def test_nothing_but_the_order(said):
    assert surely(said) is True


@pytest.mark.parametrize("said", ["跟小王说我到了", "打开设置", "问他几点来", "往下滚一点", "对。", "可以", "open the settings"])
def test_no_word_of_sending(said):
    assert surely(said) is False


@pytest.mark.parametrize("said", ["别发", "先别发。", "不发", "发了吗", "发了。", "发？", "他发了", "我来发", "明天发", "不要发送", "跟妈妈说我九点出发", "跟他说我到了，发吧", "没有发现问题", "don't send it", "送信しないで", "送って欲しくない"])
def test_what_has_to_be_understood(said):
    assert surely(said) is None


def test_the_answer_of_the_model_is_a_word(monkeypatch):
    llm, asked, answers = LLM(LLMConfig(model="m")), [], ["有", "没有", "“有”", "<think>他说发</think>有", "", "我觉得有"]

    async def chat(cfg, question, timeout):
        asked.append(question)
        return {"choices": [{"message": {"content": answers.pop(0)}}]}
    monkeypatch.setattr(llm, "chat", chat)
    assert [asyncio.run(Brain(llm).told_to_send("把这条发给他")) for _ in range(6)] == [True, False, True, True, False, False]
    assert asked[0]["messages"][0]["content"].endswith("用户说：把这条发给他") and len(asked[0]["messages"]) == 1  # nothing but the sentence

    async def away(*a):
        raise RuntimeError("no answer")
    monkeypatch.setattr(llm, "chat", away)
    assert asyncio.run(Brain(llm).told_to_send("把这条发给他")) is False


WRITE, ENTER = ("type", {"text": "我到了", "x": 500, "y": 900}), ("key", {"keys": "enter"})


@pytest.mark.parametrize("said,understood,takes,asked,sent", [
    ("写我到了发给他", True, .3, 1, True), ("他把图发给我了，回他说我到了", False, .3, 1, False), ("写我到了发给他", None, 0, 1, False), ("发吧", False, 0, 0, True), ("跟小王说我到了", True, 0, 0, False)])
def test_nothing_goes_out_before_it_is_known(tmp_path, monkeypatch, said, understood, takes, asked, sent):
    """Asked once, beside the first question; waited for only when something is about to go out."""
    execute, done = chat_box(monkeypatch, app="jp.naver.line.mac")
    me, _ = agent(tmp_path, monkeypatch, [WRITE], [ENTER], "好了。", "好了。", execute=execute)
    questions, began = [], []

    async def understands(words):
        questions.append(words)
        await asyncio.sleep(takes)
        if understood is None:
            raise RuntimeError("x")
        return understood
    me.brain.told_to_send = understands
    act = me.rt.executor.act

    async def note(cmd, frame):
        began.append((cmd.verb, len(questions)))
        return await act(cmd, frame)
    me.rt.executor.act = note
    asyncio.run(tell(me, said))
    assert questions == [said] * asked and ("press enter" in done) == sent and any(d.startswith("type") for d in done) and me.order is None
    guard.begin("别的")
    assert not guard.may_send()


@pytest.mark.parametrize("said,allowed", [
    ("把这个问卷填了交上去", True), ("填一下联系表单，然后送出去", True), ("把这个申请表发出去", True), ("填好名字和邮箱，点送信", True),
    ("把表填好并提交", True), ("请提交这份表单", True), ("submit the form", True),
    ("把表填好并提交", False), ("跟小王说我到了", False), ("先不要提交", False), ("跟他说提交表单", False), ("先别发", False), ("提交了吗？", False),
])
def test_an_unfamiliar_send_button_may_be_a_form_or_a_chat(tmp_path, monkeypatch, said, allowed):
    execute, done = chat_box(monkeypatch)
    monkeypatch.setattr(mac, "gather", lambda *a: dict(app="com.apple.Safari", place="お問い合わせ", role="AXButton", label="送信"))
    click = ("click", {"x": 950, "y": 900, "what": "送信"})
    monkeypatch.setattr(guard, "activates", lambda *a: "送信")
    replies = [[click]] if allowed else [[click], [ENTER]]  # a second try by key gets the same answer
    me, _ = agent(tmp_path, monkeypatch, *replies, "好了。", execute=execute)
    asked = []

    async def understands(words):
        asked.append(words)
        return allowed
    me.brain.told_to_send = understands
    asyncio.run(tell(me, said))
    assert asked == [said] and done.count("click 950 900") == int(allowed) and "press enter" not in done


def test_where_nothing_goes_out_nobody_waits(tmp_path, monkeypatch):
    """ "搜一下发票怎么开": it waited up to five seconds to know whether that may be sent."""
    import time
    execute, done = chat_box(monkeypatch, app="com.apple.Safari", role="AXTextField", search=True)
    me, _ = agent(tmp_path, monkeypatch, [("type", {"text": "发票怎么开", "x": 500, "y": 50, "enter": True})], [("type", {"text": "。"})], "搜了。", execute=execute)
    me.brain.told_to_send = lambda said: asyncio.sleep(9, False)
    began = time.monotonic()
    asyncio.run(tell(me, "搜一下发票怎么开"))
    assert "press enter" in done and time.monotonic() - began < 2


def test_the_user_takes_over_while_it_is_waited_for(tmp_path, monkeypatch):
    from skydive_agent.actions import hands
    execute, done = chat_box(monkeypatch, app="jp.naver.line.mac")
    me, _ = agent(tmp_path, monkeypatch, [ENTER], "好了。", execute=execute)

    async def slowly(words):
        hands.pressed()  # the user clicks into another chat
        return True

    async def understands(words):
        await asyncio.sleep(.6)
        return await slowly(words)
    me.brain.told_to_send = understands
    out = asyncio.run(tell(me, "把写好的这条发给他"))
    assert "press enter" not in done and out["status"] == "stopped"


def test_what_was_understood_of_one_sentence_is_not_true_of_the_next(tmp_path, monkeypatch):
    execute, done = chat_box(monkeypatch, app="jp.naver.line.mac")
    me, _ = agent(tmp_path, monkeypatch, "好的。", [WRITE], [ENTER], "写好了，没发。", execute=execute)

    async def slow_yes(words):
        await asyncio.sleep(.2 if "发" in words else 0)
        return True
    me.brain.told_to_send = slow_yes

    async def both():
        await tell(me, "把这条发给他")   # over before it is known
        await tell(me, "写一句我到了")
    asyncio.run(both())
    assert "press enter" not in done


@pytest.mark.parametrize("told,yes", [
    ("写好了，还没发。", True), ("写好了，在输入框里，没发，要发说一声。", True), ("要我发吗？", True), ("要发给他吗？", True), ("你说发就发。", True), ("要不要我再发一句？", True), ("It is written, not sent yet.", True), ("书いてあります。まだ送っていません。", True),
    ("发出去了，等他回。", False), ("已经发给小王了：“我晚点到”。", False), ("单按 Ctrl 本身不会触发什么。", False), ("他刚发了两张照片。", False), ("加好了，明天九点出发。", False), ("没有发现问题。", False), ("他写的是「还没发」。", False), ("写好了，发给小王，对吧？", True), ("发给妈妈，可以吗？", True), ("写好了，你看一眼再发。", True), ("他刚发了两张照片，要看吗？", False), ("发出去了，要接着问吗？", False), ("他发来一张图，要打开吗？", False),
])
def test_what_a_yes_would_be_about(told, yes):
    assert speaks_of_sending(told) == yes


@pytest.mark.parametrize("said", ["不删了", "先不删", "削除しないで", "别删", "不用删"])
def test_no_order_to_delete(said):
    assert "delete" not in orders(said)
