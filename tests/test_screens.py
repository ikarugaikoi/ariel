"""Several displays: which one is meant, what the model is told of the others, and where a place on one of them lies."""
from types import SimpleNamespace as NS

import pytest

from skydive_agent.actions import screens as s

DESK = {5: (0, 0, 1920, 1080), 3: (1920, -278, 1080, 1920), 9: (565, 1080, 960, 720)}  # the user's: main, a tall one to the right, a small one below


@pytest.fixture(autouse=True)
def desk(monkeypatch):
    monkeypatch.setattr(s, "displays", lambda: DESK)


@pytest.mark.parametrize("here,words,want", [(9, "上面", 5), (5, "下面", 9), (5, "右边", 3), (9, "左边", 0), (9, "右边", 3), (3, "左边", 5), (5, "左边", 0), (5, "up", 0), (5, "哪里", 0), (77, "上面", 0)])
def test_which_one_is_meant(monkeypatch, here, words, want):
    monkeypatch.setattr(s, "current", here)
    assert s.named(words) == want


def test_the_model_is_told_what_it_cannot_see(monkeypatch):
    monkeypatch.setattr(s, "current", 9)
    monkeypatch.setattr(s, "windows", lambda: [(1, 11, "Safari", (100, 100, 800, 600)), (2, 12, "Telegram", (1950, 0, 900, 900)), (3, 13, "GoldenDict-ng", (600, 1100, 700, 600))])
    line = s.others()
    assert "上面的屏幕：Safari" in line and "右边的屏幕：Telegram" in line and "GoldenDict" not in line
    monkeypatch.setattr(s, "displays", lambda: {9: DESK[9]})
    assert s.others() == ""


def test_a_place_lies_on_its_own_display(monkeypatch):
    from tests.fakes import REAL
    monkeypatch.setattr(s, "bounds", REAL["bounds"])
    on = lambda d: NS(display_id=d, display_bounds=DESK[d])  # noqa: E731
    assert s.point(500, 500, on(3)) == (2460, 682) and s.point(0, 0, on(9)) == (565, 1080)
    assert s.point(1000, 1000, on(5)) == (1919, 1079)  # the far edge belongs to this display, not to the next
    assert s.display_of((1900, 0, 300, 300), DESK) == 3 and s.display_of((-900, 0, 300, 300), DESK) == 0
