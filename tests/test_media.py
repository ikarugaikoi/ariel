"""a click started the video, the next one stopped it again. macOS plays and stops, without a click and without the model."""
import asyncio
import subprocess
import time

import pytest

from skydive_agent.actions import fields, guard, hands, media
from skydive_agent.agent import frames
from skydive_agent.agent.free import FreeAgent
from skydive_agent.types import ActionCommand
from tests.fakes import REAL, Script, agent, ok, runtime, tell


class Player:
    """`listens`: it does what macOS tells it."""

    def __init__(self, monkeypatch, playing, *, here=True, listens=True, there=True):
        self.playing, self.listens, self.there, self.told = playing, listens, there, []
        monkeypatch.setattr(media, "look", lambda: media.Media("com.apple.Safari", "纸飞机", self.playing) if self.there else None)
        monkeypatch.setattr(media, "set_playing", self.tell)
        monkeypatch.setattr(media, "in_view", lambda m: here)

    def tell(self, on):
        self.told.append(on)
        if self.listens:
            self.playing = on
        return media.look()


def run(tmp_path, monkeypatch, said, *replies, before=()):
    """(how it ended, what the model was shown)"""
    monkeypatch.setattr(FreeAgent, "_state", lambda self: "")
    rt, done = runtime(tmp_path)
    rt.free.brain = Script(*replies)

    async def all_():
        for words in (*before, said):
            out = await rt.submit_text(words)
        return out
    return asyncio.run(all_()), rt.free.brain.seen, done, rt


@pytest.mark.parametrize("playing", [True, False])
@pytest.mark.parametrize("said,want", [("帮我暂停一下这个视频。", False), ("继续播放", True), ("点播放", True), ("暂停", False)])
def test_it_needs_neither_a_click_nor_the_model(tmp_path, monkeypatch, playing, said, want):
    p = Player(monkeypatch, playing)
    out, seen, done, rt = run(tmp_path, monkeypatch, said)
    assert p.playing == want and len(p.told) == int(playing != want) and not seen and out["status"] == "completed"
    assert rt.free.turns[0].text.endswith(said) and rt.free.turns[1].role == "assistant"  # but the model knows of it afterwards


def test_a_remark_that_it_is_still_not_so_does_it_again(tmp_path, monkeypatch):
    p = Player(monkeypatch, False)
    real, first = p.tell, []

    def forgets(on):  # the first time it stops again by itself
        out = real(on)
        if not first:
            first.append(1)
            p.playing = False
        return out
    monkeypatch.setattr(media, "set_playing", forgets)
    _, seen, _, _ = run(tmp_path, monkeypatch, "现现在是暂停状态啊。", before=["继续播放"])
    assert p.playing and not seen


def test_a_video_elsewhere_can_be_stopped_but_is_not_started(tmp_path, monkeypatch):
    p = Player(monkeypatch, True, here=False)
    run(tmp_path, monkeypatch, "暂停")
    assert not p.playing
    p = Player(monkeypatch, False, here=False)
    _, seen, _, _ = run(tmp_path, monkeypatch, "点播放", "好了。")
    assert not p.told and seen  # the video before the eyes is another one: the model looks


@pytest.mark.parametrize("how", [{"there": False}, {"listens": False}])
def test_a_player_macos_cannot_reach_is_left_to_the_model(tmp_path, monkeypatch, how):
    Player(monkeypatch, False, **how)
    assert run(tmp_path, monkeypatch, "点播放", "好了。")[1]


def test_which_page_a_video_belongs_to():
    m = media.Media("com.apple.Safari", "【科普】纸飞机是怎么飞的", False)
    assert media.same_page(m, "com.apple.Safari", "【科普】纸飞机是怎么飞的_哔哩哔哩_bilibili")
    assert not media.same_page(m, "com.apple.Safari", "晴天 - YouTube") and not media.same_page(m, "com.google.Chrome", m.title)
    assert media.same_page(media.Media("com.apple.Music", "晴天", True), "com.apple.Music", "ミュージック")
    assert not media.same_page(media.Media("com.apple.Safari", "", False), "com.apple.Safari", "晴天")


def test_whatever_macos_answers_is_no_error(monkeypatch):
    for out in ("null", "", "x", '{"app": "a"}', "[]"):
        monkeypatch.setattr(media.subprocess, "run", lambda *a, out=out, **k: subprocess.CompletedProcess(a, 0, stdout=out))
        assert media.look() is None
    monkeypatch.setattr(media.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout='{"app": "com.apple.Music", "title": "晴天", "playing": true}'))
    assert media.look() == media.Media("com.apple.Music", "晴天", True)


# ---------------------------------------------------------------- the other things that need no model

def test_an_app_is_opened_at_once_and_when_it_does_not_open_the_model_tries(tmp_path, monkeypatch):
    out, seen, done, _ = run(tmp_path, monkeypatch, "打开备忘录")
    assert done == ['open_app "Notes"'] and not seen and out["message"] == ""
    rt, _ = runtime(tmp_path, lambda cmd, frame: asyncio.sleep(0, ok(cmd, ok=cmd.verb != "open_app", error="not found")))
    monkeypatch.setattr(FreeAgent, "_state", lambda self: "")
    rt.free.brain = Script("没有找到。")
    assert asyncio.run(rt.submit_text("打开备忘录"))["message"] == "没有找到。"


def test_the_volume_changes_once_and_not_while_somebody_speaks(tmp_path, monkeypatch):
    from skydive_agent.agent import runtime as r
    log = []

    async def script(*words, **k):
        log.append("script")
        return type("P", (), {"wait": staticmethod(lambda: asyncio.sleep(0, 0))})
    monkeypatch.setattr(r.asyncio, "create_subprocess_exec", script)
    rt, _ = runtime(tmp_path)
    rt.voice_begun = lambda: log.append("begun")  # said again by a cough it would be done twice
    assert asyncio.run(rt._volume("音量调大一点")) == "" and log == ["begun", "script"]
    rt.voice_blocked = lambda: True
    assert asyncio.run(rt._volume("音量调大一点")) is None and len(log) == 2


def test_the_name_alone(tmp_path, monkeypatch):
    out, seen, done, _ = run(tmp_path, monkeypatch, "Ariel。")
    assert out["message"] == "在，你说。" and not seen


@pytest.mark.parametrize("reason,open_after", [("user_esc", False), ("voice_cancelled", False), ("superseded_by_new_input", True)])
def test_who_stops_it_takes_the_open_question_along(tmp_path, reason, open_after):
    import time
    from skydive_agent.actions import guard
    rt, _ = runtime(tmp_path)
    rt.free.asked = (guard.Held("money", "x", "?"), time.monotonic(), ActionCommand("press", {"keys": ["enter"]}, "press enter"))
    asyncio.run(rt.stop_current(reason))
    assert (rt.free.asked is not None) == open_after


def test_whatever_breaks_the_next_sentence_finds_it_ready(tmp_path, monkeypatch):
    rt, done = runtime(tmp_path)
    ended = []

    async def note(ev):
        ended.append((ev.type, ev.data.get("status")))
    rt.on_event = note

    async def breaks(*a):
        raise RuntimeError("x")
    monkeypatch.setattr(rt.free, "run", breaks)
    out = asyncio.run(rt.submit_text("看看这个"))
    assert out["status"] == "error" and out["message"] and rt.is_idle and ("task.completed", "error") in ended and rt.goal is None


def test_nothing_goes_out_while_the_user_speaks(tmp_path):
    rt, _ = runtime(tmp_path)
    assert not rt.held_back()
    rt.set_soft_pause(True)
    assert rt.held_back()
    rt.set_soft_pause(False)
    rt.cancelled.set()
    assert rt.held_back()


def test_whoever_stops_it_is_stopped_meanwhile_and_the_next_request_is_done(tmp_path, monkeypatch):
    """Esc in the tenth of a second in which "停" was ending the task: from then on every step was called off, until a restart."""
    rt, _ = runtime(tmp_path)
    events = []

    async def note(ev):
        events.append((ev.type, ev.data.get("reason")))
    rt.on_event = note

    async def slow_to_end(said, source):
        try:
            await asyncio.sleep(9)
        finally:
            await asyncio.sleep(.1)
    monkeypatch.setattr(rt.free, "run", slow_to_end)

    async def all_():
        await rt.submit_text("看看", wait=False)
        await asyncio.sleep(.02)
        first = asyncio.create_task(rt.stop_current("voice_cancelled"))
        await asyncio.sleep(.02)
        first.cancel()
        await asyncio.gather(first, return_exceptions=True)
        assert rt.cancelled.is_set()
        monkeypatch.setattr(rt.free, "run", lambda said, source: asyncio.sleep(0, ("completed" if not rt.cancelled.is_set() else "stuck", "好了。", 1)))
        return await rt.submit_text("再看看")
    assert asyncio.run(all_())["status"] == "completed" and events[0] == ("task.stopped", "voice_cancelled")


class Page:
    """A video on a page: a click on it plays or stops it, and macOS says so after `late` more questions."""

    def __init__(self, monkeypatch, *, title="", late=0):
        self.playing, self.title, self.late, self.clicks, self.owed = False, title, late, 0, []
        monkeypatch.setattr(media, "look", self.look)
        monkeypatch.setattr(media, "set_playing", self.tell)
        monkeypatch.setattr(media, "on_top", lambda: ("com.apple.Safari", "纸飞机_哔哩哔哩"))
        monkeypatch.setattr(media, "_name", lambda bundle: "Safari")
        self.known = False

    def look(self):
        if self.owed and self.owed[0] <= 0:
            self.known, self.owed = self.playing, []
        self.owed = [n - 1 for n in self.owed]
        return media.Media("com.apple.Safari", self.title, self.known, 314.5, 545.9)

    def tell(self, on):
        self.playing = self.known = on
        return self.look()

    async def execute(self, cmd, frame):
        if cmd.verb == "click":
            self.clicks, self.playing, self.owed = self.clicks + 1, not self.playing, [self.late]
        return ok(cmd)


PLAY = [("play_video", {"playing": True})]
MIDDLE, CORNER = [("click", {"x": 739, "y": 722, "what": "播放键"})], [("click", {"x": 228, "y": 795, "what": "左下角的播放按钮"})]


def said_of(me):
    return [str(r) for t in me.turns if t.role == "tool" for _, r in t.results]


def click(what, x=100, y=100):
    return ("click", {"x": x, "y": y, "what": what})


def test_the_model_hears_that_its_click_started_the_video(tmp_path, monkeypatch):
    """the picture was late, a second click stopped it again, and the user was told that it plays."""
    page = Page(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, "放起来了。", MIDDLE, "停了。", execute=page.execute)

    async def two():
        await tell(me, "把这个放一下")
        await tell(me, "停下来吧")
    asyncio.run(two())
    first, second = said_of(me)
    assert "开始播放了" in first and "什么都没有变" not in first and "暂停了" in second and page.clicks == 2


def test_a_second_click_waits_when_the_first_has_worked_late(tmp_path, monkeypatch):
    page = Page(monkeypatch, late=1)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, [click("▶ 播放按钮", 745, 718)], "放起来了。", execute=page.execute)
    asyncio.run(tell(me, "把这个放一下"))
    first, second = said_of(me)
    assert page.clicks == 1 and page.playing and "macOS" not in first and "还没有点" in second and "开始播放了" in second


def test_but_it_can_insist(tmp_path, monkeypatch):
    """What was held back counted as done, and the call it had been told to make was refused as a repetition."""
    page = Page(monkeypatch, late=1)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, MIDDLE, MIDDLE, "又停了。", execute=page.execute)
    asyncio.run(tell(me, "点一下中间，再点一下中间"))
    assert page.clicks == 2 and not page.playing


def test_the_button_after_the_middle_of_the_picture_waits_too(tmp_path, monkeypatch):
    """first the middle of the picture, then the button in the corner, and the film stood still again."""
    page = Page(monkeypatch, late=1)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, CORNER, "在播了。", execute=page.execute)
    asyncio.run(tell(me, "把这个放一下"))
    assert page.clicks == 1 and page.playing and "还没有点" in said_of(me)[1] and "开始播放了" in said_of(me)[1]


def test_what_is_still_wanted_is_done_when_called_again(tmp_path, monkeypatch):
    full = [click("全屏", 950, 900)]
    page = Page(monkeypatch, late=1)
    me, done = agent(tmp_path, monkeypatch, MIDDLE, full, full, "好了。", execute=page.execute)
    asyncio.run(tell(me, "放这个，全屏"))
    assert "再调用一次" in said_of(me)[1] and "做了" in said_of(me)[2] and page.clicks == 2


def test_a_key_never_waits(tmp_path, monkeypatch):
    page = Page(monkeypatch, late=1)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, [("key", {"keys": "f"})], "好了。", execute=page.execute)
    asyncio.run(tell(me, "放这个，全屏"))
    assert not any("没有" in r.replace("什么都没有变", "") for r in said_of(me)) and page.clicks == 1


def test_a_click_that_is_not_held_back_says_what_was_so_before_it(tmp_path, monkeypatch):
    """Two in one breath: before the second it had begun, after it it stands still. Told only of the end, the model would not know why."""
    page = Page(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE + CORNER, "停了。", execute=page.execute)
    asyncio.run(tell(me, "点中间，再点左下角"))
    second = said_of(me)[1]
    assert page.clicks == 2 and "点之前，macOS 说：Safari 里的视频开始播放了" in second and second.index("开始播放了") < second.index("暂停了")


def test_going_on_with_the_one_from_just_now_is_an_answer_too(tmp_path, monkeypatch):
    """ "继续播放", with Bilibili behind Claude: told to look at the page in front, it could not be right."""
    page, told = Page(monkeypatch), []
    monkeypatch.setattr(media, "on_top", lambda: ("com.anthropic.claudefordesktop", "Claude"))
    monkeypatch.setattr(media, "set_playing", lambda on: told.append(on) or page.tell(on))
    me, _ = agent(tmp_path, monkeypatch, PLAY, PLAY, "放了。", execute=page.execute)
    asyncio.run(tell(me, "继续播放"))
    assert "刚才在放的那个" in said_of(me)[0] and told == [True] and page.playing


@pytest.mark.parametrize("between", [[("key", {"keys": "space"})], [("open_url", {"url": "https://b.example"})]])
def test_after_a_try_at_the_page_the_other_one_is_asked_about_again(tmp_path, monkeypatch, between):
    tabs = Tabs(monkeypatch)
    tabs.playing = False
    me, _ = agent(tmp_path, monkeypatch, PLAY, between, PLAY, "没放成。", execute=tabs.execute)
    asyncio.run(tell(me, "放一下这个"))
    assert not tabs.told and "还没有放" in said_of(me)[-1] and "不要再照做" not in said_of(me)[-1]


def test_asked_about_twice_it_may_still_be_called_again(tmp_path, monkeypatch):
    tabs = Tabs(monkeypatch)
    tabs.playing = False
    me, _ = agent(tmp_path, monkeypatch, PLAY, [click("播放键", 500, 500)], PLAY, PLAY, "放了。", execute=tabs.execute)
    asyncio.run(tell(me, "放一下这个"))
    assert [on for on, _ in tabs.told] == [True] and not any("不要再照做" in r for r in said_of(me))


def test_what_was_asked_for_in_one_breath_is_all_meant(tmp_path, monkeypatch):
    page = Page(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE * 3, "点了三下。", execute=page.execute)
    asyncio.run(tell(me, "点三下"))
    assert page.clicks == 3 and page.playing


def test_other_clicks_hear_nothing_of_it(tmp_path, monkeypatch):
    page = Page(monkeypatch)
    me, done = agent(tmp_path, monkeypatch, [("click", {"x": 100, "y": 100, "what": "点赞"})], [("key", {"keys": "space"})], "好了。")
    asyncio.run(tell(me, "点个赞"))
    assert len(done) == 3 and not any("macOS" in r for r in said_of(me)) and page.clicks == 0


def test_one_without_a_title_is_compared_by_its_length(tmp_path, monkeypatch):
    """Bilibili in Safari told macOS no title: the program cannot know that it is the one before the eyes, the model can see it."""
    page = Page(monkeypatch)
    me, done = agent(tmp_path, monkeypatch, [("play_video", {"playing": True})], [("play_video", {"playing": True})], "放了。", execute=page.execute)
    asyncio.run(tell(me, "把这个放一下"))
    first, second = said_of(me)
    assert "大约停在 05:14，全长 09:06" in first and "“”" not in first and "正在播放" in second and "什么都没有变" not in second and page.playing and page.clicks == 0


def test_in_a_test_on_the_real_mac_nobody_asks_what_the_user_listens_to(tmp_path, monkeypatch):
    Page(monkeypatch)
    monkeypatch.setattr(guard, "fence", "com.google.Chrome")
    monkeypatch.setattr(media, "look", lambda: pytest.fail("asked"))
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, "点了。")
    asyncio.run(tell(me, "点一下中间"))


@pytest.mark.parametrize("was,now,word,here", [
    (None, None, "", False), (None, ("a", "甲", False), "", False), (None, ("a", "甲", True), "“甲”开始播放了", True), (("a", "甲", True), None, "", False),
    (("a", "甲", True), ("a", "甲", True), "", False), (("a", "甲", True), ("a", "乙", True), "“乙”开始播放了", False), (("a", "甲", True), ("a", "", True), "", False),
    (("a", "", True), ("a", "甲", True), "", False), (("a", "甲", True), ("a", "甲", False), "“甲”暂停了", True), (("a", "甲", False), ("b", "乙", False), "", False),
    (("b", "歌", True), ("a", "", True), "视频开始播放了", True), (("a", "甲", True), ("b", "歌", False), "", False), (("b", "歌", True), ("b", "下一首", True), "", False), (None, ("b", "歌", True), "", False)])
def test_only_what_has_changed_before_the_eyes_is_news(monkeypatch, was, now, word, here):
    """a is the app in front."""
    monkeypatch.setattr(media, "_name", lambda bundle: bundle)
    m = lambda x: x and media.Media(*x)  # noqa: E731
    found, there = media.news(m(was), m(now), "a")
    assert there == here and ((word in found and "起作用" not in found) if word else found == "")


@pytest.mark.parametrize("title,word", [("", "没报标题"), ("纸飞机", "“纸飞机”")])
def test_whether_it_plays_can_be_asked_without_touching_it(tmp_path, monkeypatch, title, word):
    """"现在在放吗": it stopped the video to find out."""
    page = Page(monkeypatch, title=title)
    page.tell(True)
    me, _ = agent(tmp_path, monkeypatch, [("play_video", {})], "在放。", execute=page.execute)
    asyncio.run(tell(me, "现在在放吗"))
    assert page.playing and "正在播放" in said_of(me)[0] and word in said_of(me)[0]


def test_a_click_and_play_in_one_breath_start_it_once(tmp_path, monkeypatch):
    """It was told "正在播放（本来就是）……不知道是不是眼前这个", and clicked again."""
    page = Page(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, [*MIDDLE, ("play_video", {"playing": True})], "放了。", execute=page.execute)
    asyncio.run(tell(me, "帮我播放一下这个"))
    assert page.playing and page.clicks == 1 and "没有再做：macOS 说：Safari 里的视频开始播放了" in said_of(me)[1] and "不知道" not in said_of(me)[1]


# ---------------------------------------------------------------- music plays all day, and macOS may be slow

A, B = media.Media("com.apple.Music", "甲", True), media.Media("com.apple.Music", "乙", True)


def answers(monkeypatch, *seq, top=("com.apple.Safari", "网页")):
    """macOS says these one after another; the last one stays."""
    seq = list(seq)
    monkeypatch.setattr(media, "look", lambda: seq.pop(0) if len(seq) > 1 else seq[0])
    monkeypatch.setattr(media, "on_top", lambda: top)
    monkeypatch.setattr(media, "_name", lambda bundle: bundle)


@pytest.mark.parametrize("seq", [(A, B), (A, A, B), (A, None, A), (None, A)])
def test_a_song_that_goes_on_is_no_business_of_a_click(tmp_path, monkeypatch, seq):
    """"保存" did nothing, and it was told that it had worked; "关闭" was not done, because the next song began."""
    answers(monkeypatch, *seq)
    me, done = agent(tmp_path, monkeypatch, [click("保存")], [click("关闭", 500, 500), click("好", 700, 700)], "好了。")
    asyncio.run(tell(me, "存一下，关掉"))
    assert len(done) == 4 and not any("macOS" in r for r in said_of(me)) and "什么都没有变" in said_of(me)[0] and "什么都没有变" in said_of(me)[2]


def test_the_next_song_does_not_keep_a_message_from_going_out(tmp_path, monkeypatch):
    """Enter was held back, "call it again" was obeyed, and the words stood there twice."""
    monkeypatch.setattr(fields, "field_holds", lambda *a: True)
    monkeypatch.setattr(guard, "enter_sends", lambda *a: False)
    answers(monkeypatch, A, A, B)
    me, done = agent(tmp_path, monkeypatch, [click("小王")], [("type", {"text": "我到了", "enter": True})], "发了。")
    asyncio.run(tell(me, "跟小王说我到了，发送"))
    assert [d.split()[0] for d in done] == ["click", "type", "press", "say"] and "回车也按了" in said_of(me)[1]


def test_a_video_that_begins_while_music_plays_is_heard_of(tmp_path, monkeypatch):
    answers(monkeypatch, A, media.Media("com.apple.Safari", "", True))
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, "放了。")
    asyncio.run(tell(me, "把这个放一下"))
    assert "Safari 里的视频开始播放了" in said_of(me)[0] and "什么都没有变" not in said_of(me)[0]


def test_a_click_does_not_wait_for_a_slow_macos(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(media, "look", lambda: asked.append(1) or time.sleep(1))
    me, done = agent(tmp_path, monkeypatch, [click("甲")], [click("乙", 300, 300)], [click("丙", 500, 500)], "好了。")

    async def timed():
        began = time.monotonic()
        await tell(me, "点三个地方")
        return time.monotonic() - began
    quick = asyncio.run(timed())
    monkeypatch.setattr(media, "look", lambda: None)
    me, _ = agent(tmp_path, monkeypatch, [click("甲")], [click("乙", 300, 300)], [click("丙", 500, 500)], "好了。")
    assert len(done) == 4 and len(asked) == 1 and quick - asyncio.run(timed()) < 2  # it was six times a second


def test_the_user_who_clicks_while_macos_is_asked_is_noticed(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "look", lambda: time.sleep(.25))
    monkeypatch.setattr(hands, "_tap", object())
    me, done = agent(tmp_path, monkeypatch, MIDDLE, "放了。")

    async def both():
        asyncio.get_running_loop().call_later(.15, hands.pressed)
        await tell(me, "放一下")
    asyncio.run(both())
    assert not any(d.startswith("click") for d in done)


def test_an_answer_that_comes_after_the_request_is_not_kept(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(media, "look", lambda: asked.append(1) or (time.sleep(.2) if len(asked) == 2 else None) or A)
    monkeypatch.setattr(frames, "nothing_new", lambda a, b: time.sleep(.1) or True)
    me, _ = agent(tmp_path, monkeypatch, MIDDLE, "放了。")

    async def all_():
        job = asyncio.create_task(tell(me, "放一下"))
        while len(asked) < 2:
            await asyncio.sleep(.01)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        me.begin("新的一句")
        await asyncio.sleep(.35)
        assert me.played is None
    asyncio.run(all_())


# ---------------------------------------------------------------- which video is it

class Tabs:
    """An untitled video in one tab; the other tab has one macOS has not heard of."""

    def __init__(self, monkeypatch):
        self.playing, self.tab, self.told = True, "旧视频_哔哩哔哩", []
        monkeypatch.setattr(media, "look", lambda: media.Media("com.apple.Safari", "", self.playing, 100, 500))
        monkeypatch.setattr(media, "set_playing", self.tell)
        monkeypatch.setattr(media, "on_top", lambda: ("com.apple.Safari", self.tab))
        monkeypatch.setattr(media, "_name", lambda bundle: "Safari")

    def tell(self, on):
        self.told.append((on, self.tab))
        self.playing = on
        return media.look()

    async def execute(self, cmd, frame):
        if "暂停" in cmd.raw:
            self.playing = not self.playing
        if "第二个" in cmd.raw:
            self.tab = "新视频_哔哩哔哩"
        return ok(cmd)


@pytest.mark.parametrize("replies", [([click("暂停键", 500, 500)], [click("第二个视频", 900, 300)]), ([click("暂停键", 500, 500), click("第二个视频", 900, 300)],)])
def test_a_video_left_behind_in_another_tab_is_not_started(tmp_path, monkeypatch, replies):
    """"把这个停了，放右边第二个": the first one played on, unseen, and it was told that it plays."""
    tabs = Tabs(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, *replies, [("play_video", {"playing": True})], "没放成。", execute=tabs.execute)
    asyncio.run(tell(me, "把这个停了，放右边第二个"))
    assert not tabs.told and not tabs.playing and "还没有放" in said_of(me)[-1]


def test_the_one_it_has_stopped_itself_needs_no_second_look(tmp_path, monkeypatch):
    tabs = Tabs(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, [click("暂停键", 500, 500)], [("play_video", {"playing": True})], "又放了。", execute=tabs.execute)
    asyncio.run(tell(me, "停一下，再放"))
    assert tabs.told == [(True, "旧视频_哔哩哔哩")] and "不知道" not in said_of(me)[1]


def test_after_a_click_on_the_page_it_has_to_compare_again(tmp_path, monkeypatch):
    """What macOS had at hand was not the one, so it took the button on the page. That did nothing, and then the other one was started."""
    tabs, play = Tabs(monkeypatch), [("play_video", {"playing": True})]
    tabs.playing = False
    me, _ = agent(tmp_path, monkeypatch, play, [click("播放键", 500, 500)], play, "没放成。", execute=tabs.execute)
    asyncio.run(tell(me, "放一下这个"))
    assert not tabs.told and "还没有放" in said_of(me)[2]


def test_what_it_waited_for_and_clicked_is_heard_of_too(tmp_path, monkeypatch):
    page = Page(monkeypatch)
    me, _ = agent(tmp_path, monkeypatch, [("wait", {"seconds": 5, "until": "播放键出现", "x": 739, "y": 722, "what": "播放键"})], "放了。", execute=page.execute)

    async def glance(image, until, before=None, closely=False):
        await asyncio.sleep(.05)
        return True
    me.brain.glance = glance
    asyncio.run(tell(me, "等它加载好就放"))
    assert page.clicks == 1 and "开始播放了" in said_of(me)[0]


@pytest.mark.parametrize("wants,plays", [("true", True), ("false", False), (True, True), (False, False)])
def test_true_and_false_may_come_as_words(tmp_path, monkeypatch, wants, plays):
    page = Page(monkeypatch, title="纸飞机")
    page.tell(not plays)
    me, _ = agent(tmp_path, monkeypatch, [("play_video", {"playing": wants})], "好了。", execute=page.execute)
    asyncio.run(tell(me, "好"))
    assert page.playing == plays
