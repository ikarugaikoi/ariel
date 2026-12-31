"""Looking and thinking while the user is still speaking: nothing is done before they are done, and what does not hold is thrown away."""
import asyncio
import copy
import io
import time
from types import SimpleNamespace as NS

import numpy as np
import pytest
from PIL import Image, ImageDraw

from skydive_agent.actions import hands, mac
from skydive_agent.agent import brain, frames, free
from skydive_agent.agent.brain import Turn
from skydive_agent.agent.free import FreeAgent
from skydive_agent.config import LLMConfig
from skydive_agent.llm.client import LLM
from tests.fakes import Script, agent, frame, picture, tell, until
from tests.test_voice_id import go, rest, says, turn

HOME = ("qwen4", "http://127.0.0.1:8000/v1", "Qwen4")


class Slow(Script):
    """Counts what is asked and when it is given up."""
    at_home, model, brief, usage = True, HOME, False, []

    def __init__(self, *replies, takes=0.0):
        super().__init__(*replies)
        self.takes, self.read, self.log = takes, [], {"given up": 0, "looks": []}

    def aside(self):
        other = copy.copy(self)
        other.brief, other.usage = False, []
        return other

    async def ask(self, turns, only_read=False):
        if only_read:
            self.read.append(turns[-1])
            return Turn("assistant")
        try:
            await asyncio.sleep(self.takes)
        except asyncio.CancelledError:
            self.log["given up"] += 1
            raise
        return await super().ask(turns)

    async def locate(self, image, what, x, y):
        self.log["looks"].append((what, x, y))
        return []


def ready(tmp_path, monkeypatch, *replies, takes=0.0):
    me, done = agent(tmp_path, monkeypatch)
    me.brain, me.shade, me.place, me.screen, me.pulls = Slow(*replies, takes=takes), 20, "最前面：Safari", 1, 0
    me.view = mac.Snapshot(windows=((7, 70, (0, 0, 320, 180)),), front=7, title="百科", field="box", draft="")

    async def pull(within=.9):
        me.pulls += 1
        return frame(me.shade, (320, 180), display_id=me.screen)
    monkeypatch.setattr(me.rt.eyes, "pull", pull)
    me.rt.eyes.fresh = lambda: None
    monkeypatch.setattr(FreeAgent, "_state", lambda self: me.place)
    monkeypatch.setattr(free, "view", lambda: me.view)
    monkeypatch.setattr(hands, "last_press", lambda: 0.0)
    return me, done


CLICK = [("click", {"x": 500, "y": 900, "what": "元宵"})]
clicks = lambda done: [d for d in done if d.startswith("click")]  # noqa: E731


async def thinks(me, said):
    me.get_ready(said)
    await until(lambda: me.ahead.thought and me.ahead.thought.reply.done())


@pytest.mark.parametrize("draft,final,asked", [("点开元宵", "点开元宵", 1), ("点开元宵", "点开元宵？", 2), ("输入..", "输入.", 2), ("点开元", "点开元宵", 2), ("", "点开元宵", 1)])
def test_the_answer_is_used_only_for_these_words(tmp_path, monkeypatch, draft, final, asked):
    me, done = ready(tmp_path, monkeypatch, *([CLICK] * asked), "点开了。")

    async def all_():
        me.get_ready("")
        await until(lambda: me.brain.read)
        if draft:
            await thinks(me, draft)
        assert done == [] and len(me.brain.read) == 1 and me.turns == []  # nothing is touched or remembered before the words are complete
        return await tell(me, final)
    out = asyncio.run(all_())
    assert clicks(done) == ["click 500 900 # 元宵"] and out["message"] == "点开了。"
    assert len(me.brain.seen) == asked + 1 and me.turns[0].text.endswith("用户说：" + final)


def test_the_talk_is_the_same_as_without(tmp_path, monkeypatch):
    def talk(ahead):
        (tmp_path / str(ahead)).mkdir()
        me, _ = ready(tmp_path / str(ahead), monkeypatch, CLICK, "点开了。", CLICK, "又点开了。")

        async def all_():
            for words in ("点开元宵", "再点一次"):
                if ahead:
                    me.get_ready("")
                    await thinks(me, words)
                await tell(me, words)
        asyncio.run(all_())
        return [(t.role, t.text, bool(t.image), [c["name"] for c in t.calls], [r for _, r in t.results]) for t in me.turns], [[(t.role, t.text) for t in s] for s in me.brain.seen], me.brain.size
    assert talk(True) == talk(False)


def change(me, monkeypatch, what):
    if what == "a key pressed":
        monkeypatch.setattr(hands, "last_press", time.time)
    elif what == "another app":
        me.place = "最前面：LINE"
    elif what == "another window of the same name":
        me.view = mac.Snapshot(windows=((7, 71, (0, 0, 320, 180)),), front=7, title="百科", field="box", draft="")
    elif what == "another field, as empty":
        me.view = mac.Snapshot(windows=me.view.windows, front=7, title="百科", field="another box", draft="")
    elif what == "another person":
        me.view = mac.Snapshot(windows=me.view.windows, front=7, title="百科", field="box", draft="", recipient="小王")
    elif what == "nobody can tell":
        me.view = None
    elif what == "no window at all":
        me.view = mac.Snapshot()
    elif what == "no new picture":
        old = me.ahead.picture.result() if me.ahead.picture.done() else frame(20, (320, 180), display_id=1)

        async def nothing(within=.9):
            return None
        monkeypatch.setattr(me.rt.eyes, "pull", nothing)
        me.rt.eyes.shown = lambda: old
    elif what == "another screen":
        me.screen = 2
    elif what == "another picture":
        me.shade = 200
    elif what == "another model":
        me.brain.model = ("claude", "https://api.anthropic.com", "haiku")
    elif what == "something was done meanwhile":
        me.heard("暂停", "暂停了。")
    elif what == "called off":
        me.drop()


@pytest.mark.parametrize("what", ["a key pressed", "another app", "another window of the same name", "another field, as empty", "another person", "nobody can tell", "another screen",
                                  "another picture", "another model", "something was done meanwhile", "called off", "no window at all", "no new picture"])
@pytest.mark.parametrize("still_thinking", [False, True])
def test_what_no_longer_holds_is_thrown_away_at_once(tmp_path, monkeypatch, what, still_thinking):
    """A moment after it was thought, too: a picture only half a second old was taken for the present."""
    me, done = ready(tmp_path, monkeypatch, *([] if still_thinking else [CLICK]), "看过新的了。", takes=.3 if still_thinking else 0)

    async def all_():
        if still_thinking:
            me.get_ready("这是什么")
            await until(lambda: me.ahead.thought.looked.done())
        else:
            await thinks(me, "这是什么")
        thought = me.ahead.thought
        change(me, monkeypatch, what)
        out = await tell(me, "这是什么")
        await asyncio.sleep(.01)
        assert thought.task.done()  # and it does not go on in secret
        return out
    out = asyncio.run(all_())
    assert out["message"] == "看过新的了。" and clicks(done) == [] and me.place in me.brain.seen[-1][-1].text


@pytest.mark.parametrize("changed", [False, True])
def test_an_old_picture_holds_as_long_as_nothing_has_changed(tmp_path, monkeypatch, changed):
    me, _ = ready(tmp_path, monkeypatch, "想好了。", "看过新的了。")

    async def all_():
        await thinks(me, "这是什么")
        me.ahead.thought.looked.result().at -= 5
        monkeypatch.setattr(frames, "same_picture", lambda *a: not changed)
        return await tell(me, "这是什么")
    assert asyncio.run(all_())["message"] == ("看过新的了。" if changed else "想好了。")


def test_words_that_go_on_end_the_first_thought(tmp_path, monkeypatch):
    me, _ = ready(tmp_path, monkeypatch, "好。", takes=.15)

    async def all_():
        me.get_ready("打开设置")
        await until(lambda: me.ahead.thought.looked.done())
        await asyncio.sleep(.02)
        me.get_ready("打开设置里的声音")
        await asyncio.sleep(.02)
        given_up = me.brain.log["given up"]
        return given_up, await tell(me, "打开设置里的声音")
    given_up, out = asyncio.run(all_())
    assert given_up == 1 and out["message"] == "好。" and len(me.brain.seen) == 1


def test_nothing_that_was_called_off_comes_back(tmp_path, monkeypatch):
    """B waited for A, B was called off, A went on and put its answer down during another task."""
    me, _ = ready(tmp_path, monkeypatch, "别的做完了。", "现在才想的。", takes=.05)

    async def all_():
        me.get_ready("第一句")
        me.get_ready("第二句")
        me.drop()
        await tell(me, "别的")
        assert me.ahead is None
        return await tell(me, "第一句")
    assert asyncio.run(all_())["message"] == "现在才想的。"


def test_a_noise_ends_it_and_so_does_a_stop(tmp_path, monkeypatch):
    me, done = ready(tmp_path, monkeypatch, "一", "二", takes=.3)

    async def all_():
        me.get_ready("点开元宵")
        await until(lambda: me.ahead.thought.looked.done())
        await asyncio.sleep(.02)
        me.not_ready()
        await asyncio.sleep(.02)
        assert me.ahead is None and me.brain.log["given up"] == 1
        me.get_ready("点开元宵")
        await until(lambda: me.ahead.thought.looked.done())
        job = asyncio.create_task(tell(me, "点开元宵"))
        await until(lambda: me.turns)
        await asyncio.sleep(.02)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        await asyncio.sleep(.02)
        assert job.cancelled() and me.brain.log["given up"] == 2
    asyncio.run(all_())
    assert done == []


def test_a_stop_at_the_moment_the_thought_ends_is_a_stop(tmp_path, monkeypatch):
    """Both were given up at once, and the request took its own end for that of the thought: it asked again and spoke."""
    me, done = ready(tmp_path, monkeypatch, "不该说的", takes=.3)

    async def all_():
        me.get_ready("点开元宵")
        await until(lambda: me.ahead.thought.looked.done())
        job = asyncio.create_task(tell(me, "点开元宵"))
        await until(lambda: me.turns)
        await asyncio.sleep(.02)
        thought = me.aimed or [t for t in asyncio.all_tasks() if "Thought._go" in repr(t)][0]
        thought.cancel()
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        return job.cancelled()
    assert asyncio.run(all_()) and done == [] and me.brain.seen == []


def test_a_thought_that_fails_is_asked_again(tmp_path, monkeypatch):
    me, _ = ready(tmp_path, monkeypatch, "好了。")

    class Broken(Slow):
        async def ask(self, turns, only_read=False):
            raise RuntimeError("no answer")

    async def all_():
        monkeypatch.setattr(me.brain, "aside", lambda: Broken())
        me.get_ready("这是什么")
        await until(lambda: me.ahead.thought.task.done())
        return await tell(me, "这是什么")
    assert asyncio.run(all_())["message"] == "好了。"


@pytest.mark.parametrize("still_thinking", [False, True])
def test_where_it_clicks_nothing_may_have_moved(tmp_path, monkeypatch, still_thinking):
    """The button sat in a part of the screen that is always moving, and was left out when the pictures were compared."""
    me, done = ready(tmp_path, monkeypatch, CLICK, [("click", {"x": 100, "y": 100, "what": "元宵"})], "点开了。", takes=.2 if still_thinking else 0)
    asked = []
    monkeypatch.setattr(frames, "same_spot", lambda one, other, x, y: asked.append((x, y)))

    async def all_():
        if still_thinking:
            me.get_ready("点开元宵")
            await until(lambda: me.ahead.thought.looked.done())
        else:
            await thinks(me, "点开元宵")
        await tell(me, "点开元宵")
    asyncio.run(all_())
    assert clicks(done) == ["click 100 100 # 元宵"] and (500.0, 900.0) in asked


def test_a_caret_that_blinks_is_no_change_and_a_tick_is_one():
    def shot(*boxes):
        im = Image.new("RGB", (1920, 1080), "white")
        for box in boxes:
            ImageDraw.Draw(im).rectangle(box, fill="black")
        out = io.BytesIO()
        im.save(out, "JPEG")
        return out.getvalue()
    caret, tick, button, far = (960, 520, 961, 548), (950, 530, 966, 546), (900, 500, 1000, 540), (100, 100, 400, 400)
    same = lambda *marks: frames.same_spot(shot(), shot(*marks), 500, 500)  # noqa: E731
    assert same() and same(caret) and same(far) and not same(tick) and not same(button)


def test_a_change_of_model_meanwhile_sends_nothing_there():
    now = brain.Brain(LLM(LLMConfig(dialect="qwen4", base_url="http://127.0.0.1:8000/v1", model="m")))
    aside = now.aside()
    now.llm.use(LLMConfig(dialect="claude", base_url="https://api.anthropic.com", model="claude-haiku-5-5"))
    assert aside.at_home and aside.cfg.base_url == "http://127.0.0.1:8000/v1" and not aside.claude and now.claude and not now.at_home


def test_nothing_goes_on_behind_a_request_that_has_ended(tmp_path, monkeypatch):
    me, _ = ready(tmp_path, monkeypatch, CLICK, "点开了。")
    monkeypatch.setattr(mac, "aimed", lambda *a: (3, True, False))  # no second look is needed

    async def slow(image, what, x, y):
        await asyncio.sleep(5)
    me.brain.locate = slow

    async def all_():
        await thinks(me, "点开元宵")
        thought = me.ahead.thought
        await tell(me, "点开元宵")
        await asyncio.sleep(.01)
        assert thought.task.done() and thought.spot.cancelled() and me.first is me.aimed is None
    asyncio.run(all_())


def test_the_place_to_click_is_looked_at_once_and_for_one_click(tmp_path, monkeypatch):
    me, done = ready(tmp_path, monkeypatch, CLICK, CLICK, "点了两次。")
    monkeypatch.setattr(mac, "aimed", lambda *a: (0, False, True))

    async def all_():
        await thinks(me, "点开元宵")
        await until(lambda: me.ahead.thought.spot.done())
        assert len(me.brain.log["looks"]) == 1
        await tell(me, "点开元宵")
    asyncio.run(all_())
    assert len(clicks(done)) == 2 and len(me.brain.log["looks"]) == 2  # ahead for the first, and again for the second


@pytest.mark.parametrize("why", ["a yes is waited for", "it is not on this Mac"])
def test_when_nothing_is_got_ready(tmp_path, monkeypatch, why):
    me, _ = ready(tmp_path, monkeypatch)
    if why == "a yes is waited for":
        me.asked = (NS(kind="money", question="?"), time.monotonic())
    else:
        me.brain.at_home = False

    async def all_():
        me.get_ready("")
        me.get_ready("可以")
        await asyncio.sleep(.05)
    asyncio.run(all_())
    assert me.ahead is None and me.pulls == 0 and me.brain.read == [] and me.brain.seen == []


@pytest.mark.parametrize("dialect,url,own,home", [
    ("qwen4", "http://127.0.0.1:8000/v1", "", True), ("qwen4", "http://localhost:1234/v1", "", True), ("qwen4", "https://api.example.com/v1", "", False), ("qwen4", "http://192.168.1.5:8000/v1", "", False),
    ("qwen4", "http://home:8001/v1", "http://home:8001/v1/", True), ("qwen4", "http://elsewhere:8001/v1", "http://home:8001/v1", False),
    ("claude", "https://api.anthropic.com", "", False), ("claude", "http://127.0.0.1:8000/v1", "", False), ("claude", "http://home:8001/v1", "http://home:8001/v1", False)])
def test_only_a_model_of_the_users_own_hears_half_sentences(dialect, url, own, home):
    mine = brain.Brain(LLM(LLMConfig(dialect=dialect, base_url=url, model="m", own_server=own)))
    assert mine.at_home is home
    mine.brief, mine.size, mine.usage = True, 5, [1]
    aside = mine.aside()
    aside.size, _ = 99, aside.usage.append(2)
    assert aside.brief is False and (mine.brief, mine.size, mine.usage) == (True, 5, [1])


def test_a_small_dot_is_something_new_and_what_moves_by_itself_is_not():
    def shot(*marks):
        im = Image.new("RGB", (1920, 1080), "white")
        for box, colour in marks:
            ImageDraw.Draw(im).ellipse(box, fill=colour)
        out = io.BytesIO()
        im.save(out, "JPEG")
        return out.getvalue()
    red, green, whale = ((300, 400, 312, 412), (200, 60, 60)), ((300, 400, 312, 412), (30, 133, 60)), ((1720, 800, 1900, 1000), "orange")
    moving = np.zeros((180, 320), bool)
    moving[128:176, 280:320] = True
    same = frames.same_picture
    assert same(shot(), shot()) and not same(shot(), shot(red)) and not same(shot(red), shot(green)) and not same(shot(), shot(red, whale), moving)
    assert same(shot(), shot(whale), moving) and not same(shot(), shot(whale))


def listening(like, words):
    t, log, _ = turn(like, words)
    got = []
    r = t.s.runtime
    r.get_ready, r.free.not_ready, r.free.drop = got.append, lambda: got.append("not ready"), lambda: got.append("not ready")
    return t, log, got


def test_the_voice_tells_it_when_to_begin():
    t, log, got = listening(.8, "打开设置")

    async def run():
        await says(t, "打开设置", .8)
        assert got == ["", "打开设置"] and ("task", "打开设置") in log
    go(run)


@pytest.mark.parametrize("words,like", [("嗯", .8), ("停", .8), ("大家好，欢迎来到今天的节目", .05)])
def test_a_noise_a_stop_and_somebody_else_end_it(words, like):
    t, log, got = listening(like, "打开设置")

    async def run():
        await says(t, "打开设置", .8)  # after something was done before, as well
        rest(t)
        got.clear()
        await says(t, words, like)
        assert got[-1] == "not ready" and len([e for e, _ in log if e == "task"]) == 1
    go(run)
