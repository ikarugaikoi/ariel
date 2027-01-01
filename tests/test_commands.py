"""The user's own commands: what stands in the file is run, word for word, and nothing else."""
import asyncio
import os
import time

import pytest

from skydive_agent.actions import commands, guard
from skydive_agent.agent.brain import TOOLS, tools
from skydive_agent.intent import answer
from tests.fakes import agent, tell, until

BOOT, OFF = "把 Windows 电脑开机", "把 Windows 电脑关机"


@pytest.fixture
def table(tmp_path, monkeypatch):
    monkeypatch.setattr(commands, "FILE", tmp_path / "my_commands.txt")

    def write(text):
        commands.FILE.write_text(text, encoding="utf-8")
        os.utime(commands.FILE, (0, write.at))
        write.at += 1
    write.at = 1
    return write


def calls(which): return [("run_command", {"which": which})]


def test_what_the_file_says(table):
    assert commands.known() == [] and tools() is TOOLS
    table(f"# 干什么 = 命令\n\n{BOOT} = wakewin -f\n  {OFF}（先问） = ssh pc 'shutdown /s /t 0'\n没有命令 =\n没有等号\n= echo\n看版本 = A=1 zsh --version\n")
    assert commands.known() == [commands.Command(BOOT, "wakewin -f"), commands.Command(OFF, "ssh pc 'shutdown /s /t 0'", True), commands.Command("看版本", "A=1 zsh --version")]
    assert commands.read("开灯（直接）=a\n关灯 (直接) (先问) = b")== [commands.Command("开灯", "a", direct=True), commands.Command("关灯", "b", asks=True)]
    mine = tools()[-1]
    assert len(tools()) == len(TOOLS) + 1 and mine["parameters"]["properties"]["which"]["enum"] == [BOOT, OFF, "看版本"] and "wakewin" not in str(mine)  # what it is stays here
    assert commands.named("把Windows电脑开机。") is None and commands.named("开机") is None
    table(f"{BOOT} = other\n")
    assert commands.named(BOOT).line == "other"
    commands.FILE.unlink()
    assert commands.known() == []


def test_it_runs_and_what_it_wrote_is_told(tmp_path, monkeypatch, table):
    table("写一行 = echo $HOME; echo 好了 >&2\n出错 = echo 连不上; exit 3\n要密码 = read x && echo $x\n")
    for which, word in (("写一行", "成功。它输出的是："), ("出错", "没有成功（代码 3）。它输出的是：连不上"), ("要密码", "没有成功（代码 1）"), ("别的", "没有这一条")):
        me, _ = agent(tmp_path, monkeypatch, calls(which), "说完了。")
        assert asyncio.run(tell(me, "来一下"))["message"] == "说完了。"
        assert word in me.brain.seen[1][-1].results[0][1], which
    assert not {k for k in os.environ if k.startswith("SKYDIVE_")} or "SKYDIVE" not in str(me.brain.seen)


def test_a_long_one_goes_on_and_the_user_hears_of_it(tmp_path, monkeypatch, table):
    monkeypatch.setattr(commands, "AT_ONCE_S", .05)
    table(f"{BOOT} = echo x >> {tmp_path}/ran; sleep .5; echo 起来了\n坏的 = sleep .2; echo 先; echo 没找到; exit 1\n")
    me, _ = agent(tmp_path, monkeypatch, calls(BOOT), "在开了。", calls(BOOT), "还在开。", calls("坏的"), "在做了。", "嗯。")
    said = []

    async def heard(text, ask):
        said.append(text)

    async def all_():
        me.rt.executor.say = heard
        assert (await tell(me, "Windows 开机"))["message"] == "在开了。" and "要一会儿" in me.brain.seen[1][-1].results[0][1]
        await tell(me, "Windows 开机")
        assert "没有再来一次" in me.brain.seen[3][-1].results[0][1]
        await until(lambda: f"好了：{BOOT}。" in said)
        await tell(me, "那个坏的")
        assert f"“{BOOT}”跑完了，成功" in me.brain.seen[4][-1].text and "起来了" in me.brain.seen[4][-1].text
        await until(lambda: "没有成功：坏的。没找到" in said)
        await tell(me, "嗯")
        assert "没有成功，代码 1" in me.brain.seen[6][-1].text and not me.running
    asyncio.run(all_())
    assert (tmp_path / "ran").read_text() == "x\n"


def test_nothing_is_said_in_the_middle_of_something_else(tmp_path, monkeypatch, table):
    monkeypatch.setattr(commands, "AT_ONCE_S", .01)
    table(f"{BOOT} = sleep .1\n")
    me, _ = agent(tmp_path, monkeypatch, calls(BOOT), "在开了。")
    said = []

    async def heard(text, ask):
        said.append(text)

    async def all_():
        me.rt.executor.say = heard
        await tell(me, "Windows 开机")
        me.rt.set_soft_pause(True)  # the user is speaking
        await asyncio.sleep(.6)
        assert not any(t and t.startswith("好了") for t in said)
        me.rt.set_soft_pause(False)
        me.rt.still_speaking = lambda: True  # to an idle Ariel
        await asyncio.sleep(.6)
        assert not any(t.startswith("好了") for t in said)
        me.rt.still_speaking = lambda: False
        me.asked = (guard.Held("delete", "x", "删掉吗？"), time.monotonic(), None)  # a "好的" now would be a yes to this
        await asyncio.sleep(.6)
        assert not any(t.startswith("好了") for t in said)
        me.asked = None
        me.offers_to_send = lambda: True  # "写好了，还没发。"
        await asyncio.sleep(.6)
        assert not any(t.startswith("好了") for t in said)
        me.offers_to_send = lambda: False
        await until(lambda: f"好了：{BOOT}。" in said)
    asyncio.run(all_())


def test_the_user_speaks_on(tmp_path, monkeypatch, table):
    """What was run is known, whenever he does, and it runs once."""
    table(f"{BOOT} = echo x >> {tmp_path}/ran; sleep .3\n")

    async def speak_on(after, *replies):
        me, _ = agent(tmp_path, monkeypatch, calls(BOOT), *replies)
        (tmp_path / "ran").unlink(missing_ok=True)
        await me.rt.submit_text("开机", wait=False)
        await until(lambda: (tmp_path / "ran").exists())
        await after(me)
        await me.rt.submit_text("开机，快一点")
        return me

    async def at_once(me): await asyncio.sleep(.02)

    async def when_done(me):
        slow = asyncio.Event()
        me._look_again = lambda *a: slow.wait()  # it is done, and only the new picture is waited for
        await asyncio.sleep(.5)

    me = asyncio.run(speak_on(at_once, calls(BOOT), "开了。"))
    now = me.brain.seen[1]
    assert "已经执行了，别再执行" in now[-1].text and "没有再来一次" in me.brain.seen[2][-1].results[0][1] and (tmp_path / "ran").read_text() == "x\n"
    async def and_again(me):  # "开机" … "一下" … "吧": three requests, and it is over after the first
        await asyncio.sleep(.02)
        await me.rt.submit_text("开机一下", wait=False)
        await asyncio.sleep(.5)
        assert me.running == {}

    async def while_reading(me):  # over, and what macOS says of the place is being read
        me._look_again = nothing
        me._state = lambda: time.sleep(.6) or ""
        await asyncio.sleep(.5)

    async def nothing(*a): return False

    asyncio.run(speak_on(and_again, calls(BOOT), "嗯。", calls(BOOT), "开了。", "开了。"))
    assert (tmp_path / "ran").read_text() == "x\n"
    me = asyncio.run(speak_on(while_reading, "开了。"))
    assert any("执行完了，成功" in r[1] for t in me.brain.seen[1] for r in t.results)
    me = asyncio.run(speak_on(when_done, "开了。"))
    assert any("执行完了，成功" in r[1] for t in me.brain.seen[1] for r in t.results) and (tmp_path / "ran").read_text() == "x\n"


def test_news_is_not_lost_and_told_to_no_other_model(tmp_path, monkeypatch, table):
    me, _ = agent(tmp_path, monkeypatch, "好。", "好。")
    me.news = ["（跑完了。）"]
    pull = me.rt.eyes.pull

    async def slow():
        await asyncio.sleep(.2)
        return await pull()

    async def all_():
        me.rt.eyes.pull = slow
        await me.rt.submit_text("那个", wait=False)
        await asyncio.sleep(.05)
        me.rt.eyes.pull = pull
        await me.rt.submit_text("那个呢")
    asyncio.run(all_())
    assert me.brain.seen[-1][-1].text.startswith("（跑完了。）") and me.news == []
    me.news = ["（它输出的是：只在本机的内容）"]
    me.forget()
    asyncio.run(tell(me, "你好"))
    assert "本机" not in str(me.brain.seen[-1][-1].text)


def test_names_that_differ_in_a_sign(table):
    table("音量+ = up\n音量- = down\n开灯 = on\n\u200b关灯（先问）\u200b = off\n")
    assert [commands.named(n) and commands.named(n).line for n in ("音量+", "音量-", "音量", "开灯。", "关灯")] == ["up", "down", None, None, "off"] and commands.named("关灯").asks


def test_only_marks_and_spaces_may_differ_in_a_tool_name(table):
    table(f"{OFF}（先问） = off\n音量 +（直接） = up\n关 灯 = one\n关  灯 = two")
    assert commands.named("把Windows电脑关机") == commands.named(OFF + " (先问)") == commands.Command(OFF, "off", asks=True)
    assert commands.named("音量+").direct and not commands.named("音量-")
    assert commands.named("关 灯").line == "one" and commands.named("关灯") is None


@pytest.mark.parametrize("yes", ["可以，执行吧", "可以", "执行吧", "嗯，对"])
def test_what_is_to_be_asked_is_asked(tmp_path, monkeypatch, table, yes):
    table(f"{OFF}（先问） = echo x >> {tmp_path}/ran\n")
    me, _ = agent(tmp_path, monkeypatch, calls(OFF.replace(" ", "")), calls(OFF), "关了。", calls(OFF), "好，不关。")
    first = asyncio.run(tell(me, "把 Windows 关了"))
    assert first["message"] == f"要执行“{OFF}”吗？" and me.open_question() == f"command:{OFF}" and not (tmp_path / "ran").exists()
    asyncio.run(tell(me, yes))
    assert (tmp_path / "ran").read_text() == "x\n" and "执行完了，成功" in me.brain.seen[1][-1].text
    asyncio.run(tell(me, "把 Windows 关了"))
    asyncio.run(tell(me, "不要"))
    assert (tmp_path / "ran").read_text() == "x\n"
    for said, yes in (("执行吧", True), ("好的，那就关吧", True), ("关机", True), ("关掉", None), ("开吧", None), ("关灯", None), ("不要", False), ("好的", True)):
        assert answer(f"command:{OFF}", said) is yes, said
    assert answer("command:启动虚拟机", "关了吧") is None and answer("command:启动虚拟机", "启动吧")


def test_not_in_a_voice_nobody_knows_and_not_in_a_test(tmp_path, monkeypatch, table):
    table(f"{BOOT} = echo x >> {tmp_path}/ran\n")
    me, _ = agent(tmp_path, monkeypatch, calls(BOOT), "没听准。", calls(BOOT), "测试。")
    me.rt.voice_known = False
    asyncio.run(tell(me, "开机"))
    assert "没听准" in me.brain.seen[1][-1].results[0][1]
    me.rt.voice_known = True
    monkeypatch.setattr(guard, "fence", "com.example")
    asyncio.run(tell(me, "开机"))
    assert "测试" in me.brain.seen[3][-1].results[0][1] and not (tmp_path / "ran").exists()


def test_said_as_it_stands_there_no_model_is_asked(tmp_path, monkeypatch, table):
    from skydive_agent.agent.runtime import Runtime
    quick = Runtime._quick
    table(f"Windows 开机（直接） = echo x >> {tmp_path}/ran\n慢的（直接） = sleep 1\n坏的（直接） = echo 没找到; exit 1\n关机（先问） = false\n开灯 = false\n")
    monkeypatch.setattr(commands, "AT_ONCE_S", .2)
    me, _ = agent(tmp_path, monkeypatch, *["模型答的。"] * 7)
    monkeypatch.setattr(me.rt, "_quick", lambda goal: quick(me.rt, goal))

    async def all_():
        assert (await tell(me, "Windows 开机。"))["message"] == "好了：Windows 开机。"
        assert (await tell(me, "呃，帮我 windows开机一下吧"))["message"] == "好了：Windows 开机。"
        assert (await tell(me, "慢的"))["message"] == "在做了：慢的。"
        assert "没有成功（代码 1）" in (await tell(me, "坏的"))["message"] and not me.brain.seen
        for other in ("先别，Windows 开机", "不，打开 Safari", "Windows 开机了吗", "跟 Claude 说 Windows 开机", "关机", "开灯"):
            assert (await tell(me, other))["message"] == "模型答的。"
        me.rt.voice_known = False
        assert (await tell(me, "Windows 开机"))["message"] == "模型答的。"
    asyncio.run(all_())
    assert (tmp_path / "ran").read_text() == "x\nx\n"


def test_nothing_is_a_yes_before_the_question_was_heard(tmp_path, monkeypatch, table):
    """ "关机" … "关机！", said again before Ariel has asked."""
    table(f"{OFF}（先问） = echo x >> {tmp_path}/ran\n")
    me, _ = agent(tmp_path, monkeypatch, calls(OFF), calls(OFF), "好。")

    async def all_():
        slow = asyncio.Event()

        async def not_yet(): await slow.wait()  # it is still being said
        me.delivered, usual = not_yet, me.delivered
        await me.rt.submit_text("关机", wait=False)
        await until(lambda: me.asked is not None)
        await asyncio.sleep(.05)
        me.rt.said_at = time.monotonic()
        me.delivered = usual
        out = await me.rt.submit_text("关机")
        assert out["message"] == f"要执行“{OFF}”吗？" and not (tmp_path / "ran").exists()
        me.rt.said_at = time.monotonic()
        await me.rt.submit_text("执行吧")
        assert (tmp_path / "ran").read_text() == "x\n"
    asyncio.run(all_())


def test_a_yes_is_for_the_command_as_it_was_asked(tmp_path, monkeypatch, table):
    for name, other in (("删除旧备份", "备份吧"), ("断开连接", "连吧")):
        assert answer("command:" + name, other) is None
        assert answer("command:" + name, name + "吧")
    table(f"{OFF}（先问） = true")
    me, _ = agent(tmp_path, monkeypatch, calls(OFF), "好。")
    asyncio.run(tell(me, OFF))
    table(f"{OFF} = echo x >> {tmp_path}/ran")
    out = asyncio.run(tell(me, "可以"))
    assert not (tmp_path / "ran").exists() and "变了" in out["message"]


def test_questions_are_no_shortcut(table):
    table("重启（直接） = restart\n音量+（直接） = up")
    assert commands.said("重启").direct and commands.said("音量-") is None
    for words in ("重启？", "重启?", "重启了吗", "重启要几分钟", "重启要多久", "告诉他重启", "先别重启"):
        assert commands.said(words) is None


@pytest.mark.parametrize("words", ["硬盘还剩多少", "看一下硬盘还剩多少空间", "能不能帮我把 Windows 打开", "可以帮我测个网速吗", "你能把 Windows 电脑开机吗"])
def test_a_model_choice_needs_no_yes_unless_marked(tmp_path, monkeypatch, table, words):
    table(f"查一下（直接） = echo x >> {tmp_path}/ran")
    me, _ = agent(tmp_path, monkeypatch, calls("查一下"), "好了。")
    asyncio.run(tell(me, words))
    assert not me.open_question() and (tmp_path / "ran").read_text() == "x\n"


def test_once_per_order_even_if_it_finishes_at_once(tmp_path, monkeypatch, table):
    table(f"测试网速 = echo x >> {tmp_path}/ran")
    me, _ = agent(tmp_path, monkeypatch, calls("测试网速"), calls("测试网速"), "好了。", calls("测试网速"), "好了。")
    for n in (1, 2):
        asyncio.run(tell(me, "帮我测一下网速"))
        assert (tmp_path / "ran").read_text() == "x\n" * n


def test_direct_output_stays_here_on_failure_and_late_success(tmp_path, monkeypatch, table):
    from skydive_agent.agent.runtime import Runtime
    table("查状态（直接） = echo private; exit 1\n做备份（直接） = sleep .1; echo private")
    me, _ = agent(tmp_path, monkeypatch, "好。")
    monkeypatch.setattr(me.rt, "_quick", lambda goal: Runtime._quick(me.rt, goal))
    monkeypatch.setattr(commands, "AT_ONCE_S", .05)

    async def all_():
        assert "private" in (await tell(me, "查状态"))["message"]
        await tell(me, "做备份")
        await asyncio.gather(*me.watching)
        await tell(me, "你好")
    asyncio.run(all_())
    text = "".join(t.text for t in me.brain.seen[0])
    assert "private" not in text and "跑完了，成功" in text and "代码 1" in text


def test_a_pause_in_a_shortcut_is_punctuation_but_a_sign_counts(table):
    table("打开 Windows 电脑（直接） = a\n重启 Wi-Fi（直接） = b\n打开“工作”文件夹（直接） = c\n音量+（直接） = up\n音量-（直接） = down")
    for words in ("打开，Windows 电脑。", "打开 Windows 电脑.", "打开 Windows 电脑…"):
        assert commands.said(words).line == "a"
    assert commands.said("重启 WiFi。").line == "b" and commands.said("打开工作文件夹").line == "c"
    assert commands.said("音量-。").line == "down" and commands.said("音量+。").line == "up"
    assert not commands.said("音量") and not commands.said("打开，Windows 电脑？")
    table("开，灯（直接） = a\n开、灯（直接） = b")
    assert not commands.said("开灯") and commands.said("开，灯").line == "a"
    assert commands.said("开，灯。").line == "a"


def test_three_calls_in_one_reply_and_a_retry_after_failure(tmp_path, monkeypatch, table):
    table("灯调亮一格 = up\n连上 = connect")
    ran = []

    async def run(one):
        ran.append(one.line)
        return int(one.line == "connect" and ran.count("connect") == 1), ""
    monkeypatch.setattr(commands, "run", run)
    up, connect = calls("灯调亮一格"), calls("连上")
    me, _ = agent(tmp_path, monkeypatch, up * 3, up, "好了。", connect, connect, connect, "连上了。")

    async def both():
        await tell(me, "灯调亮三格")
        assert ran == ["up"] * 3
        await tell(me, "连上，不行就再试一次")
    asyncio.run(both())
    assert ran == ["up"] * 3 + ["connect"] * 2


@pytest.mark.parametrize("does,said,yes", [
    ("关掉虚拟机，腾出内存", "关吧", True), ("关掉虚拟机，腾出内存", "可以，关吧", True), ("关掉虚拟机，腾出内存", "对，关掉", True), ("关掉虚拟机，腾出内存", "关灯", None),
    (OFF, "关吧", True), (OFF, "关机吧", True), (OFF, "开吧", None), ("删除旧备份", "删吧", True), ("删除旧备份", "备份吧", None), ("恢复备份", "备份吧", None),
    ("断开连接", "断开吧", True), ("断开连接", "连吧", None), ("取消关机", "关机吧", None), ("取消关机", "取消", False)])
def test_a_yes_may_name_what_is_done_but_not_what_it_is_done_to(does, said, yes):
    assert answer("command:" + does, said) is yes
