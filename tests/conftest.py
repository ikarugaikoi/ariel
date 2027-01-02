# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import asyncio
import os

import pytest

from tests.fakes import REAL

# Starlette's TestClient calls itself "testserver"; the local API answers to this Mac's own names only (api/security.py).
os.environ.setdefault("SKYDIVE_ALLOWED_HOSTS", "testserver")

@pytest.fixture(autouse=True)
def _nothing_of_the_real_mac(request, monkeypatch):
    """Whoever uses this Mac while the tests run is not part of them, and no test clicks, types, plays or changes the volume there.
    a test that says "暂停视频" stopped a video that was really playing, every time the tests ran."""
    from skydive_agent.actions import commands, fields, guard, hands, mac, media, screens
    monkeypatch.setattr(commands, "FILE", commands.FILE.with_name("no commands in a test"))
    plain = {"app": "com.example.app", "owner": "com.example.app", "label": "Named", "role": "AXGroup", "place": "Example"}
    for name, instead in {"gather": lambda verb, points: dict(plain), "typing_goes_to_us": lambda: False, "front_pid": lambda: None, "running_apps": lambda: [], "user_acted_at": lambda: 0.0, "clicked_at": lambda: 0.0,
                          "mouse_busy": lambda quiet: False, "turning": lambda quiet: False, "pointer_position": lambda: (0.0, 0.0), "return_pointer": lambda pos: None,
                          "let_go": lambda: None, "tap_modifier": lambda keys: None, "click_with": lambda point, key: None}.items():
        REAL.setdefault(name, getattr(mac, name))
        monkeypatch.setattr(mac, name, instead)
    REAL.setdefault("bounds", screens.bounds)
    monkeypatch.setattr(screens, "displays", lambda: {1: (0, 0, 1920, 1080)})
    monkeypatch.setattr(screens, "bounds", lambda frame: (0.0, 0.0, 1000.0, 1000.0))
    monkeypatch.setattr(fields, "before_caret", lambda app: None)
    REAL.setdefault("wake_field", fields.wake)
    monkeypatch.setattr(fields, "wake", lambda app, wanted: True)
    monkeypatch.setattr(hands, "watch", lambda on_escape=None: False)
    monkeypatch.setattr(hands, "_pressed_at", 0.0)
    monkeypatch.setattr(guard, "fence", "")
    hands.begin()
    if request.node.name != "test_whatever_macos_answers_is_no_error":  # that one gives the answers itself
        monkeypatch.setattr(media, "_ask", lambda *words: None)
    monkeypatch.setattr(media, "volume", lambda to=None, by=None, mute=None: None)
    real = asyncio.create_subprocess_exec

    async def only_harmless(*words, **k):
        return await real(*(("/usr/bin/true",) if str(words[0]).rsplit("/", 1)[-1] in ("osascript", "afplay", "say", "open") else words), **k)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", only_harmless)


@pytest.fixture(autouse=True)
def fresh():
    """Every test has a conversation of its own."""
    from skydive_agent.actions import scope
    before = scope._current.set(scope.Scope())
    yield scope.now()
    scope._current.reset(before)
