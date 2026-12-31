"""Waiting, when the quick look does not know what it sees, and when something else on the screen moves."""
import asyncio
import io
import time

import numpy as np
import pytest
from PIL import Image

from skydive_agent.actions import screens
from skydive_agent.agent import steps
from tests.fakes import frame, tell
from tests.test_watch import GO, set_up, told

LONG = {**GO, "seconds": 20}
ON = [("click", {"x": 500, "y": 400, "what": "亮的地方"})]


def close_looks(me, know=80, slow=0.1):
    """The close look knows it from `know` on, the quick one only from 128. Returns when each close one began."""
    quick, began = me.brain.glance, []

    async def glance(image, until, before=None, closely=False):
        if not closely:
            return await quick(image, until)
        began.append(time.monotonic())
        await asyncio.sleep(slow)
        return Image.open(io.BytesIO(image)).convert("L").getpixel((9, 90)) >= know
    me.brain.glance = glance
    return began


def test_what_the_quick_look_does_not_know_the_close_one_does(tmp_path, monkeypatch):
    """What to wait for was guessed ("写着 Go", and there stood "Click!"): it waited until its time was over."""
    me, clicked, _, shown, go = set_up(tmp_path, monkeypatch, [("wait", LONG)], "点了。", changes=[(0.4, 90)])
    close_looks(me)
    asyncio.run(go())
    assert len(clicked) == 1 and clicked[0][0] - shown[90] < 1.2 and told(me)[0].startswith("等到了")


def test_the_eyes_stay_on_the_screen_while_it_looks_closely(tmp_path, monkeypatch):
    """it went back to have a look for itself, and in that very second the moment came: 1.7 s instead of 0.4."""
    me, clicked, _, shown, go = set_up(tmp_path, monkeypatch, [("wait", LONG)], "点到了。", changes=[(0.4, 60), (1.5, 230)])
    began = close_looks(me, know=300, slow=2.5)
    asyncio.run(go())
    assert began and began[0] < shown[230] and len(clicked) == 1 and clicked[0][0] - shown[230] < 0.3


def test_it_does_not_click_what_is_no_longer_there(tmp_path, monkeypatch):
    me, clicked, _, _, go = set_up(tmp_path, monkeypatch, [("wait", {**GO, "seconds": 3})], "没等到。", changes=[(0.4, 90), (1.1, 40)])
    close_looks(me, slow=0.8)
    asyncio.run(go())
    assert not clicked and "没有等到" in told(me)[0]


def test_a_download_is_looked_at_ever_more_seldom(tmp_path, monkeypatch):
    me, _, _, _, go = set_up(tmp_path, monkeypatch, [("wait", {"until": "变亮了", "seconds": 9})], "还没好。", changes=[(n * 0.3, 60 if n % 2 else 100) for n in range(1, 29)])
    began = close_looks(me, know=300)
    asyncio.run(go("好了告诉我"))
    assert 3 <= len(began) <= 6 and began[-1] - began[-2] > began[1] - began[0]


@pytest.mark.parametrize("then", [("key", {"keys": "enter"}), ("type", {"text": "你好", "enter": True}), ("click", {"x": 300, "y": 300, "what": "确定"})])
def test_what_was_to_follow_is_not_done_when_it_did_not_come(tmp_path, monkeypatch, then):
    me, clicked, _, _, go = set_up(tmp_path, monkeypatch, [("wait", {"until": "变亮了", "seconds": 1.5}), then], "还没好。", changes=[(0.3, 90)])
    close_looks(me, know=300)
    did, act = [], me.rt.executor.act

    async def noted(cmd, f):
        did.append(cmd.raw)
        return await act(cmd, f)
    me.rt.executor.act = noted
    asyncio.run(go("等它好了按回车"))
    assert [d for d in did if not d.startswith("say")] == [] and not clicked and "没有做" in told(me)[1]


def test_what_changed_while_it_was_still_thinking_is_a_change(tmp_path, monkeypatch):
    """It saw the screen, thought for a second, and what it waits for had come and stood there: nothing ever changed again."""
    me, clicked, _, shown, go = set_up(tmp_path, monkeypatch, [("wait", LONG)], "点了。", changes=[(0.25, 90)])
    began, real = close_looks(me), me.brain.ask

    async def slowly(turns):
        await asyncio.sleep(0.5)
        return await real(turns)
    me.brain.ask = slowly
    asyncio.run(go())
    assert began and clicked and clicked[0][0] - shown[90] < 2.5


def test_after_a_click_in_the_same_breath_the_page_from_before_it_is_no_measure(tmp_path, monkeypatch):
    """[click 开始, wait "颜色变了"]: the start page had just gone, and that was true at once."""
    def start(n, show):
        if n == 1:
            show(90)
            asyncio.get_running_loop().call_later(2.4, show, 230)
    me, clicked, _, shown, go = set_up(tmp_path, monkeypatch, [("click", {"x": 1, "y": 1, "what": "开始"}), ("wait", LONG)], "点到了。", on_click=start)
    look, compared = me.brain.glance, []

    async def glance(image, until, before=None, closely=False):
        compared.append(before)
        return not closely and await look(image, until)
    me.brain.glance = glance
    asyncio.run(go())
    assert compared[0] is None and len(clicked) == 2 and clicked[1][0] - shown[230] < 0.3


def painted(monkeypatch, me, paint):
    """The screen is `paint(seconds)`: an array of 180 x 320 x 3, ten times a second."""
    from dataclasses import replace
    eyes, now = me.rt.eyes, []

    def tick(began=None):
        began = began or time.monotonic()
        out = io.BytesIO()
        Image.fromarray(paint(time.monotonic() - began).astype(np.uint8)).resize((1920, 1080), Image.NEAREST).save(out, "JPEG", quality=92)
        now[:] = [replace(frame(20, (1920, 1080)), jpeg_bytes=out.getvalue())]
        eyes.note(now[0], True)
        asyncio.get_running_loop().call_later(0.1, tick, began)

    async def after(*a, **k):
        return eyes.keep(now[0], "after")
    eyes.shown = lambda: now[0]
    monkeypatch.setattr(eyes, "answered", after)
    monkeypatch.setattr(eyes, "after", after)

    async def run(said):
        began = time.monotonic()
        tick()
        await tell(me, said)
        return time.monotonic() - began
    return run


def test_a_film_may_go_on_around_the_button(tmp_path, monkeypatch):
    """ "能跳过了就点跳过": while it looked closely the film had moved on, and every yes was thrown away."""
    me, clicked, _, _, _ = set_up(tmp_path, monkeypatch, [("wait", LONG)], "跳过了。")

    def paint(t):
        a = np.full((180, 320, 3), 40)
        a[20:160, 40:280] = 40 + int(t * 10) * 37 % 60
        if t > 0.8:
            a[69:75, 150:170] = 230  # 500,400 is its middle
        return a

    async def glance(image, until, before=None, closely=False):
        if not closely:
            return False
        await asyncio.sleep(0.5)
        return Image.open(io.BytesIO(image)).convert("L").getpixel((960, 432)) > 200
    me.brain.glance = glance
    assert asyncio.run(painted(monkeypatch, me, paint)("能跳过了就点")) < 5 and len(clicked) == 1


def test_when_it_stands_still_at_last_it_is_looked_at_soon(tmp_path, monkeypatch):
    """ "Claude 写完了告诉我": the longer it had written, the later it was noticed that it was done, up to 15 s."""
    me, _, _, _, _ = set_up(tmp_path, monkeypatch, [("wait", {"until": "写完了", "seconds": 40})], "写完了。")
    done = []

    def paint(t):
        a = np.full((180, 320, 3), 20)
        a[20:20 + int(min(t, 9) * 15), 40:280] = 200
        return a

    async def glance(image, until, before=None, closely=False):
        done.append(closely)
        return closely and Image.open(io.BytesIO(image)).convert("L").getpixel((960, 6 * 150)) > 100
    me.brain.glance = glance
    assert asyncio.run(painted(monkeypatch, me, paint)("写完了告诉我")) < 13 and sum(done) < 9


def test_a_caret_that_blinks_does_not_keep_it_from_seeing_that_all_is_still(tmp_path, monkeypatch):
    """Every chat and every terminal has one: it never "stood still", and the quick look was asked at every blink."""
    me, _, _, _, _ = set_up(tmp_path, monkeypatch, [("wait", {"until": "写完了", "seconds": 40})], "写完了。")
    asked = []

    def paint(t):
        a = np.full((180, 320, 3), 20)
        a[20:20 + int(min(t, 7) * 18), 40:280] = 200
        if int(t * 2) % 2:
            a[170:174, 60] = 250
        return a

    async def glance(image, until, before=None, closely=False):
        asked.append((time.monotonic(), closely))
        return closely and Image.open(io.BytesIO(image)).convert("L").getpixel((960, 6 * 140)) > 100
    me.brain.glance = glance
    assert asyncio.run(painted(monkeypatch, me, paint)("写完了告诉我")) < 12


def test_a_very_small_change_is_looked_at_closely_too(tmp_path, monkeypatch):
    """A tick in a box, a small button that lights up: a thousandth of the screen was asked for, that is 57 cells."""
    me, _, _, _, _ = set_up(tmp_path, monkeypatch, [("wait", {"until": "打勾了", "seconds": 12})], "好了。")

    def paint(t):
        a = np.full((180, 320, 3), 40)
        if t > 0.8:
            a[90:93, 160:164] = 250
        return a

    async def glance(image, until, before=None, closely=False):
        return closely and Image.open(io.BytesIO(image)).convert("L").getpixel((970, 548)) > 200
    me.brain.glance = glance
    assert asyncio.run(painted(monkeypatch, me, paint)("好了告诉我")) < 4


def test_what_the_click_brought_at_once_is_looked_at_closely_too(tmp_path, monkeypatch):
    """[click 保存, wait "保存好了"]: it was there in the first picture, the quick look did not know it, and nothing changed any more."""
    me, _, _, shown, go = set_up(tmp_path, monkeypatch, [("click", {"x": 1, "y": 1, "what": "保存"}), ("wait", {"until": "好了", "seconds": 15})], "好了。", on_click=lambda n, show: show(90))
    close_looks(me)
    began = time.monotonic()
    asyncio.run(go("保存一下，好了告诉我"))
    assert time.monotonic() - began < 4 and told(me)[1].startswith("等到了")


def test_haiku_counts_in_pixels(tmp_path, monkeypatch):
    me, _, _, _, go = set_up(tmp_path, monkeypatch, [("wait", {**GO, "seconds": 1, "x": 160, "y": 90})], "没等到。")
    spots = []
    monkeypatch.setattr(screens, "aside", lambda spot, f: spots.append(spot))
    monkeypatch.setattr(type(me.brain), "to_thousand", lambda self, x, y, size: (x / size[0] * 1000, y / size[1] * 1000))
    asyncio.run(go())
    assert spots[0] == (500, 500)


# ---------------------------------------------------------------- only what it is about

def desk(monkeypatch, *windows, front=7):
    """`windows`: (process, layer, x, y, width, height), front to back, on a display of 1000 x 1000."""
    import Quartz

    from skydive_agent.actions import mac
    monkeypatch.setattr(mac, "front_pid", lambda: front)
    monkeypatch.setattr(Quartz, "CGWindowListCopyWindowInfo", lambda *a: [
        {"kCGWindowOwnerPID": p, "kCGWindowLayer": layer, "kCGWindowAlpha": 1, "kCGWindowOwnerName": "x", "kCGWindowBounds": {"X": x, "Y": y, "Width": w, "Height": h}} for p, layer, x, y, w, h in windows])


SHOT = frame(20, (320, 180))
COMPANION, CHAT, PAGE, METER = (5, 3, 700, 700, 200, 300), (6, 0, 600, 0, 400, 400), (7, 0, 100, 100, 800, 800), (8, 0, 0, 0, 1000, 1000)


def looked_at(out, x, y):
    return not out[int(y * 0.18), int(x * 0.32)]


def test_only_the_window_that_it_is_about_is_watched(monkeypatch):
    desk(monkeypatch, COMPANION, PAGE, METER)
    for spot in ((500, 500), None):
        out = screens.aside(spot, SHOT)
        assert looked_at(out, 500, 500) and not looked_at(out, 800, 850) and not looked_at(out, 50, 50)


def test_its_own_menu_belongs_to_it_and_a_clear_pane_hides_nothing(monkeypatch):
    desk(monkeypatch, (9, 25, 0, 0, 1000, 1000), (7, 101, 200, 200, 100, 100), PAGE)
    assert looked_at(screens.aside((500, 500), SHOT), 250, 250) and looked_at(screens.aside(None, SHOT), 250, 250)


@pytest.mark.parametrize("windows,front", [((), 7), ((PAGE,), 99), (((7, 0, 5000, 100, 800, 800),), 7)])
def test_when_the_window_is_not_known_the_whole_screen_counts(monkeypatch, windows, front):
    desk(monkeypatch, *windows, front=front)
    assert screens.aside(None, SHOT) is None


def test_both_windows_of_the_program_in_front_are_watched(monkeypatch):
    desk(monkeypatch, (7, 0, 0, 0, 400, 400), (6, 0, 300, 300, 200, 200), (7, 0, 500, 500, 400, 400))
    out = screens.aside(None, SHOT)
    assert looked_at(out, 200, 200) and looked_at(out, 800, 800) and not looked_at(out, 450, 350) and not looked_at(out, 950, 100)


def test_a_bubble_over_the_place_and_the_page_under_it(monkeypatch):
    desk(monkeypatch, (5, 3, 450, 450, 200, 100), COMPANION, PAGE, METER)
    out = screens.aside((500, 500), SHOT)
    assert looked_at(out, 500, 500) and looked_at(out, 200, 200) and not looked_at(out, 50, 50)


def test_the_pointer_is_no_window_to_be_watched(monkeypatch):
    desk(monkeypatch, (1, 2147483630, 480, 480, 48, 48), PAGE)
    assert looked_at(screens.aside((500, 500), SHOT), 200, 200)


def test_what_comes_in_another_window_is_found_too(tmp_path, monkeypatch):
    monkeypatch.setattr(steps, "ANYWHERE_S", 1.0)
    monkeypatch.setattr(screens, "aside", lambda spot, f: np.ones((180, 320), dtype=bool))
    me, _, _, shown, go = set_up(tmp_path, monkeypatch, [("wait", {"until": "来了", "seconds": 15})], "来了。", changes=[(0.5, 90)])
    began = close_looks(me)
    asyncio.run(go("来了告诉我"))
    assert began and began[0] - shown[90] < 5 and told(me)[0].startswith("等到了")


def test_what_moves_beside_it_draws_no_look(tmp_path, monkeypatch):
    """Companion asleep in the corner: each of her "z" was looked at, and then it went to look for itself."""
    corner = np.ones((180, 320), dtype=bool)
    corner[:, :160] = False
    monkeypatch.setattr(screens, "aside", lambda spot, f: corner)
    me, clicked, looked, _, go = set_up(tmp_path, monkeypatch, [("wait", {**GO, "seconds": 5})], "没等到。")
    began, eyes, now = close_looks(me), me.rt.eyes, []
    from dataclasses import replace

    def tick(n=0):
        a = np.full((180, 320, 3), 20, dtype=np.uint8)
        a[120:150, 250:290] = 220 if n % 2 else 90
        out = io.BytesIO()
        Image.fromarray(a).save(out, "JPEG", quality=95)
        now[:] = [replace(frame(20, (320, 180)), jpeg_bytes=out.getvalue())]
        eyes.note(now[0], True)
        asyncio.get_running_loop().call_later(0.2, tick, n + 1)

    async def after(*a, **k):
        return eyes.keep(now[0], "after")
    eyes.shown = lambda: now[0]
    monkeypatch.setattr(eyes, "answered", after)
    monkeypatch.setattr(eyes, "after", after)

    async def run():
        tick()
        await tell(me, "等它亮了就点")
    asyncio.run(run())
    assert not clicked and not began and len(looked) <= 3  # every 3 s all the same: a notice may have come
