"""When does the screen count as changed, and which picture is the answer to a step?"""
import asyncio
import io
import time

import pytest
from PIL import Image, ImageDraw

from skydive_agent.agent import frames
from skydive_agent.agent.frames import Eyes, changed_part, fit
from skydive_agent.agent.history import HistoryStore
from skydive_agent.types import ScreenFrame

PAGE, LIT = (300, 200, 1500, 900), (900, 500, 960, 530)


def jpeg(n=0, draw=None, size=(1920, 1080)):
    b, im = io.BytesIO(), Image.new("RGB", size, (n % 256, 90, 90))
    if draw:
        ImageDraw.Draw(im).rectangle(draw, fill="white")
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


def shot(ago=0.0, draw=None, display=1, jpg=None):
    return ScreenFrame(jpg or jpeg(0, draw), 1920, 1080, 0, time.time() - ago, display_id=display)


def answered(tmp_path, coming, patience=0.7, fresh=None, since=None):
    """(the picture that is taken for the answer, after how long)"""
    async def go():
        eyes, loop = Eyes(HistoryStore(tmp_path, "t"), fresh=fresh), asyncio.get_running_loop()
        before = shot(1)
        for at, f in coming:
            loop.call_later(at, lambda f=f, at=at: eyes.note(ScreenFrame(f.jpeg_bytes, 1920, 1080, 0, f.ts if f.ts < before.ts else time.time(), display_id=f.display_id), True))
        began = time.monotonic()
        got = await eyes.answered(before, "x", patience, since=since if since is not None else time.time() - 0.01)
        return got, time.monotonic() - began
    return asyncio.run(go())


def test_it_waits_for_the_page_and_not_longer(tmp_path):
    page = shot(draw=PAGE)
    got, took = answered(tmp_path, [(0.2, page)])
    assert got.jpeg_bytes == page.jpeg_bytes and 0.2 < took < 0.5


def test_a_page_right_after_the_button_lit_up_is_taken(tmp_path):
    page = shot(draw=PAGE)
    got, took = answered(tmp_path, [(0.02, shot(draw=LIT)), (0.07, page)])
    assert got.jpeg_bytes == page.jpeg_bytes and took < 0.45


def test_an_old_picture_and_another_screen_are_no_answer(tmp_path):
    assert answered(tmp_path, [], 0.2)[0] is None
    assert answered(tmp_path, [(0.02, shot(9, draw=PAGE))], 0.2)[0] is None
    assert answered(tmp_path, [(0.02, shot(draw=PAGE, display=2))], 0.2)[0] is None


def test_what_changed_before_the_click_is_no_answer_to_it(tmp_path):
    early, page = (0.0, shot(draw=(900, 500, 960, 560))), shot(draw=PAGE)
    assert answered(tmp_path, [early], 0.25, since=time.time() + 0.1)[0] is None
    assert answered(tmp_path, [early, (0.2, page)], 0.5, since=time.time() + 0.1)[0].jpeg_bytes == page.jpeg_bytes


def test_a_small_switch_is_found_by_looking_oneself(tmp_path):
    got, took = answered(tmp_path, [], 0.9, lambda: shot(draw=(900, 500, 938, 522)))
    assert got is not None and took < 0.85


def test_a_page_that_never_rests_is_taken_as_it_is(tmp_path):
    got, took = answered(tmp_path, [(0.05 * n, shot(draw=(600, 100, 700 + 40 * n, 900))) for n in range(1, 18)], 0.9)
    assert got is not None and took < 0.85


def test_a_slow_screenshot_does_not_stretch_the_wait(tmp_path):
    async def slow():
        await asyncio.sleep(2)
    assert answered(tmp_path, [], 0.3, slow)[1] < 0.45


def test_a_picture_from_before_the_step_does_not_show_what_came_of_it(tmp_path):
    eyes = Eyes(HistoryStore(tmp_path, "t"), shown=lambda: shot(5))
    eyes.AT_LEAST_S = 0.1
    old = asyncio.run(eyes.after("x"))
    assert old is not None  # nothing newer comes: better than none, after having waited for it
    now = shot(-0.2, draw=PAGE)
    eyes.shown = lambda: now
    assert asyncio.run(eyes.after("x")).jpeg_bytes == now.jpeg_bytes


def film(n, page):
    im = Image.new("RGB", (1920, 1080), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((1500, 760, 1860, 1000), fill=(40 * n % 255, 120, 255 - 40 * n % 255))
    if page:
        d.rectangle((200, 200, 900, 700), fill="black")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


def test_a_film_in_the_corner_is_no_answer_but_a_page_that_slides_in_is(tmp_path):
    now = time.time()

    def seen(pictures, every, last=0.1):
        eyes = Eyes(HistoryStore(tmp_path, "t"))
        for n, jpg in enumerate(pictures):
            eyes.note(ScreenFrame(jpg, 1920, 1080, 0, now - last - (len(pictures) - 1 - n) * every, display_id=1), False)
        return eyes
    video = [film(n, False) for n in range(10)]
    eyes = seen(video, 0.2)
    moving, before, after, paged = eyes.moving(now, 1), film(7, False), film(10, False), film(10, True)
    assert changed_part(before, after) > 0.01 and changed_part(before, after, moving) == 0 and changed_part(before, paged, moving) > 0.02
    assert eyes.moving(now + 60, 1) is None and eyes.moving(now, 2) is None
    assert seen(video, 0.05).moving(now, 1) is None and seen(video, 0.2, 1.0).moving(now, 1) is None  # over in half a second; or it has come to rest
    assert seen([jpeg(60 * n) for n in range(10)], 0.2).moving(now, 1) is None  # when everything moves nothing can be left out


def test_a_picture_that_is_too_large_is_made_smaller_and_still_lies_where_it_lay():
    big = ScreenFrame(jpeg(size=(3840, 2160)), 3840, 2160, 3, 5.0, (0, 0, 1920, 1080), 4)
    small = fit(big, 1920)
    assert (small.width, small.height, small.seq, small.ts, small.display_bounds, small.display_id) == (1920, 1080, 3, 5.0, (0, 0, 1920, 1080), 4) and fit(small, 1920) is small


@pytest.mark.parametrize("broken", [b"", b"no picture"])
def test_a_broken_picture_is_a_change_and_no_error(broken):
    assert not frames.same_picture(jpeg(), broken) and not frames.nothing_new(jpeg(), broken)
