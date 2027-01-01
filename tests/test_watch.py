"""Waiting for something: the eyes stay on the screen, and what was waited for is answered at once, not at the next look."""
import asyncio
import io
import time

import pytest
from PIL import Image

from skydive_agent.actions import hands
from tests.fakes import agent, frame, ok, tell

GO = {"until": "变亮了", "seconds": 3, "x": 500, "y": 400, "what": "亮的地方"}


def set_up(tmp_path, monkeypatch, *replies, changes=(), on_click=None):
    """`changes`: (after how many seconds, how bright the screen is then). Brighter than 128 is what is waited for."""
    clicked, looked, shown, now = [], [], {}, []

    async def act(cmd, _):
        if cmd.verb == "click":
            clicked.append((time.monotonic(), cmd.raw))
            me.rt.dispatched_at = time.time()
            if on_click:
                on_click(len(clicked), show)
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, *replies, execute=act)
    eyes = me.rt.eyes

    def show(shade):
        shown[shade] = time.monotonic()
        now[:] = [frame(shade, (320, 180))]
        eyes.note(now[0], True)

    async def glance(image, until, before=None, closely=False):
        if closely:
            return False
        looked.append(Image.open(io.BytesIO(image)).convert("L").getpixel((9, 90)))
        await asyncio.sleep(0.02)
        return looked[-1] > 128

    async def after(*a, **k):
        return eyes.keep(now[0], "after")
    me.brain.glance, eyes.shown = glance, lambda: now[0]
    monkeypatch.setattr(eyes, "answered", after)
    monkeypatch.setattr(eyes, "after", after)

    async def go(said="等它亮了就点"):
        show(20)
        loop = asyncio.get_running_loop()
        for at, what in changes:
            loop.call_later(at, *((show, what) if isinstance(what, int) else (what,)))
        return await tell(me, said)
    return me, clicked, looked, shown, go


def told(me):
    return [r[1] for t in me.turns if t.role == "tool" for r in t.results]


def test_it_clicks_the_moment_it_comes(tmp_path, monkeypatch):
    me, clicked, looked, shown, go = set_up(tmp_path, monkeypatch, [("wait", GO)], "点到了。", changes=[(0.8, 60), (1.3, 220)])
    asyncio.run(go())
    assert len(clicked) == 1 and 0 < clicked[0][0] - shown[220] < 0.25
    assert "等到了" in told(me)[0] and "一出现就点了" in told(me)[0] and [v > 128 for v in looked] == [False, False, True]


def test_a_still_screen_is_looked_at_once(tmp_path, monkeypatch):
    me, clicked, looked, _, go = set_up(tmp_path, monkeypatch, [("wait", {**GO, "seconds": 1.3})], "没等到。")
    asyncio.run(go())
    assert not clicked and len(looked) == 1 and "没有等到" in told(me)[0]


def test_without_a_place_it_only_comes_back(tmp_path, monkeypatch):
    me, clicked, _, shown, go = set_up(tmp_path, monkeypatch, [("wait", {"until": "变亮了", "seconds": 5})], "好了。", changes=[(0.3, 220)])
    began = time.monotonic()
    asyncio.run(go())
    assert not clicked and time.monotonic() - began < 1.5 and told(me)[0].startswith("等到了")


def test_the_users_hand_ends_the_waiting(tmp_path, monkeypatch):
    me, clicked, _, _, go = set_up(tmp_path, monkeypatch, [("click", {"x": 1, "y": 1, "what": "开始"}), ("wait", GO)], "好了。", changes=[(1.2, hands.pressed), (1.6, 220)])
    out = asyncio.run(go())
    assert len(clicked) == 1 and out["status"] == "stopped"


def test_the_screen_from_before_the_click_is_not_what_it_waits_for(tmp_path, monkeypatch):
    """Click and wait in one breath: the page of the last round, still bright, was there before the click."""
    def start(n, show):
        if n == 1:
            asyncio.get_running_loop().call_later(0.1, show, 30)
            asyncio.get_running_loop().call_later(0.6, show, 230)
    me, clicked, looked, shown, go = set_up(tmp_path, monkeypatch, [("click", {"x": 1, "y": 1, "what": "再来"}), ("wait", GO)], "好了。", changes=[(0.0, 200)], on_click=start)
    asyncio.run(go())
    assert len(clicked) == 2 and clicked[1][0] >= shown[230]


def test_many_rounds_are_no_repetition(tmp_path, monkeypatch):
    def after(n, show):
        loop = asyncio.get_running_loop()
        loop.call_later(0.01, show, 20)
        loop.call_later(0.15, show, 220)
    me, clicked, _, _, go = set_up(tmp_path, monkeypatch, *([[("wait", GO)]] * 7), "玩完了。", changes=[(0.1, 220)], on_click=after)
    out = asyncio.run(go())
    assert len(clicked) == 7 and out["status"] == "completed"


def test_a_look_that_fails_is_a_no(tmp_path, monkeypatch):
    me, clicked, _, _, go = set_up(tmp_path, monkeypatch, [("wait", {**GO, "seconds": 1})], "没等到。", changes=[(0.2, 220)])

    async def broken(image, until):
        raise RuntimeError("no answer")
    me.brain.glance = broken
    asyncio.run(go())
    assert not clicked and "没有等到" in told(me)[0]


@pytest.mark.parametrize("args", [{"seconds": 0.2}, {"seconds": 0.2, "until": ""}])
def test_a_plain_wait_is_a_plain_wait(tmp_path, monkeypatch, args):
    me, clicked, looked, _, go = set_up(tmp_path, monkeypatch, [("wait", args)], "好了。")
    asyncio.run(go())
    assert not clicked and not looked and "等过了" in told(me)[0]


@pytest.mark.parametrize("when", ["looking", "about to click"])
def test_the_button_changes_while_the_quick_look_answers(tmp_path, monkeypatch, when):
    me, clicked, looked, _, go = set_up(tmp_path, monkeypatch, [("wait", GO)], "点了。", changes=[(.1, 220), (.35, 230)])
    usual = me.brain.glance if when == "looking" else me.rt.cleared

    async def glance(*args, **kw):
        yes = await usual(*args, **kw)
        if yes and len(looked) == 2:
            me.rt.eyes.note(frame(30, (320, 180)), True)
        return yes
    if when == "looking":
        me.brain.glance = glance
    else:
        me.rt.cleared = glance
    asyncio.run(go())
    assert looked == [20, 220, 30, 230] and len(clicked) == 1


def test_a_pulsing_button_is_clicked_after_a_second_yes(tmp_path, monkeypatch):
    me, clicked, looked, _, go = set_up(tmp_path, monkeypatch, [("wait", {**GO, "seconds": 1})], "点了。", changes=[(.1, 220)])
    look = me.brain.glance

    async def pulse(*args, **kw):
        yes = await look(*args, **kw)
        if yes:
            me.rt.eyes.note(frame(150 if looked[-1] == 220 else 220, (320, 180)), True)
        return yes
    me.brain.glance = pulse
    asyncio.run(go())
    assert len(clicked) == 1 and looked == [20, 220, 150]
