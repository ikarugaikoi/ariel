"""Whoever takes the mouse has it: Ariel fought the user for the pointer for 54 seconds."""
import asyncio
import time
from types import SimpleNamespace

import pytest

from skydive_agent.actions import hands, mac
from skydive_agent.actions.executor import Executor
from skydive_agent.types import ActionCommand
from tests.fakes import agent, frame, ok, tell

CLICK = ("click", {"x": 500, "y": 500, "what": "保存"})
AGAIN = ("click", {"x": 200, "y": 300, "what": "关闭"})


def run(me, said="帮我存一下"):
    return asyncio.run(tell(me, said))


def pointer(monkeypatch, at):
    monkeypatch.setattr(mac, "pointer_position", lambda: at[0])


def test_a_click_of_the_users_ends_it(tmp_path, monkeypatch):
    done = []

    async def act(cmd, frame):
        done.append(cmd.raw)
        await asyncio.sleep(0.01)
        hands.pressed()
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [CLICK], [AGAIN], "都弄好了。", execute=act)
    out = run(me)
    assert len([d for d in done if d.startswith("click")]) == 1 and out["status"] == "stopped" and "继续" in out["message"]
    assert not me.turns[-1].calls and me.turns[-1].role == "assistant" and "用户自己" in me.turns[-2].results[0][1]
    assert me.open_question() is not None  # so that "继续" alone is not taken for a noise


def test_the_pointer_taken_elsewhere_ends_it_and_a_tremble_does_not(tmp_path, monkeypatch):
    for to, clicks in ((30.0, 2), (300.0, 1)):
        at, done = [(100.0, 100.0)], []
        me, _ = agent(tmp_path, monkeypatch, [CLICK], [AGAIN], "好了。")
        pointer(monkeypatch, at)
        ask = me.brain.ask

        async def slowly(turns):
            if len(done):
                at[0] = (100.0 + to, 100.0)
            return await ask(turns)
        plain = me.rt.executor.execute

        async def act(cmd, frame):
            done.extend([cmd.raw] if cmd.verb == "click" else [])
            return await plain(cmd, frame)
        monkeypatch.setattr(me.brain, "ask", slowly)
        monkeypatch.setattr(me.rt.executor, "execute", act)
        assert (run(me)["status"] == "stopped") == (clicks == 1) and len(done) == clicks


def test_the_rest_of_several_steps_is_not_done(tmp_path, monkeypatch):
    done = []

    async def act(cmd, frame):
        done.append(cmd.raw)
        await asyncio.sleep(0.01)
        hands.pressed()
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [CLICK, AGAIN, ("key", {"keys": "enter"})], "好了。", execute=act)
    assert run(me)["status"] == "stopped" and len([d for d in done if not d.startswith("say")]) == 1
    assert len(me.turns[-2].results) == 3


def test_a_click_before_the_first_step_only_makes_it_look_again(tmp_path, monkeypatch):
    me, done = agent(tmp_path, monkeypatch, [CLICK], [CLICK], "好了。")
    ask, n = me.brain.ask, []

    async def meanwhile(turns):
        n.append(1)
        if len(n) == 1:
            await asyncio.sleep(0.01)
            monkeypatch.setattr(hands, "_pressed_at", time.time())
        return await ask(turns)
    monkeypatch.setattr(me.brain, "ask", meanwhile)
    monkeypatch.setattr(me.rt.eyes, "after", lambda label: asyncio.sleep(0, frame(9, (320, 180))))
    out = run(me)
    assert out["status"] == "completed" and len([d for d in done if d.startswith("click")]) == 1
    assert "屏幕可能已经变了" in me.turns[-4].results[0][1]


def test_what_needs_no_hands_goes_on(tmp_path, monkeypatch):
    async def act(cmd, frame):
        await asyncio.sleep(0.01)
        hands.pressed()
        return ok(cmd)
    me, _ = agent(tmp_path, monkeypatch, [CLICK], [("wait", {"seconds": 0.2})], "页面上说已经保存了。", execute=act)
    assert run(me)["message"] == "页面上说已经保存了。"


def test_a_new_request_starts_anew(tmp_path, monkeypatch):
    me, done = agent(tmp_path, monkeypatch, [CLICK], "好了。")
    hands.starting(); hands.over(); time.sleep(0.01); hands.pressed()
    assert hands.taken()
    monkeypatch.setattr(hands, "_pressed_at", time.time() - 1)
    assert run(me)["status"] == "completed" and any(d.startswith("click") for d in done)


def test_waiting_for_the_hands_to_rest(monkeypatch):
    at = [(0.0, 0.0)]
    pointer(monkeypatch, at)
    assert hands.rest() == (True, False)
    monkeypatch.setattr(mac, "mouse_busy", lambda quiet: True)  # moved a moment ago
    t = time.monotonic()
    assert hands.rest(0.1, 1.0) == (True, True) and time.monotonic() - t < 0.4
    n = []

    def trembles():
        n.append(1)
        return (float(len(n) % 3), 0.0)
    monkeypatch.setattr(mac, "pointer_position", trembles)  # the table shakes
    assert hands.rest(0.1, 1.0) == (True, True)
    monkeypatch.setattr(mac, "pointer_position", lambda: (n.append(1), (len(n) * 10.0, 0.0))[1])
    assert hands.rest(0.1, 0.4) == (False, True)


def test_no_click_goes_out_once_the_user_has_the_mouse(monkeypatch):
    """And the pointer goes back to where it was only if it is still where the click left it."""
    at, sent = [(0.0, 0.0)], []
    pointer(monkeypatch, at)
    monkeypatch.setattr(mac, "return_pointer", lambda home: at.__setitem__(0, home))

    class Hands(Executor):
        leaves = (300.0, 300.0)

        async def send(self, verb, args, frame, facts):
            sent.append(verb)
            at[0] = self.leaves
    mine, click = Hands(), ActionCommand("click", {"x": 300, "y": 300}, "click 300 300")
    do = lambda: asyncio.run(mine.execute(click, None))  # noqa: E731
    assert do().ok and at[0] == (0.0, 0.0)
    mine.leaves = (900.0, 20.0)  # the user's hand was quicker
    assert do().ok and at[0] == (900.0, 20.0)
    hands.starting(); hands.over()
    at[0] = (0.0, 400.0)
    assert do().error == hands.BUSY and len(sent) == 2


def event(tag=0, pid=0, window=0):
    return {"tag": tag, "pid": pid, "window": window}


@pytest.mark.parametrize("click,what,hand", [
    (True, event(), True), (False, event(), True), (True, event(tag=mac.MARK, pid=7), False), (False, event(tag=mac.MARK), False), *((False, event(tag=t), False) for t in mac.OURS),
    (False, event(pid=812), False),  # a dictation program that puts its words in with a made-up cmd+v
    (True, event(window=5), False), (True, event(window=6), True),
])
def test_a_hand_or_a_program(click, what, hand):
    q = SimpleNamespace(kCGEventSourceUserData="tag", kCGEventSourceUnixProcessID="pid", kCGMouseEventWindowUnderMousePointer="window", kCGWindowListOptionIncludingWindow=8,
                        CGEventGetIntegerValueField=lambda e, k: e[k],
                        CGWindowListCopyWindowInfo=lambda o, n: [{"kCGWindowOwnerPID": 1, "kCGWindowOwnerName": "Ariel" if n == 5 else "Safari"}])
    assert hands.by_hand(q, click, what) == hand


def test_the_answer_to_a_click_comes_after_the_click(tmp_path, monkeypatch):
    """The second look took a second, a video went on meanwhile, and a picture from before the click was taken for its effect."""
    me, _ = agent(tmp_path, monkeypatch, [CLICK], "关掉了。")
    seen, sent = [], []

    async def act(cmd, frame):
        await asyncio.sleep(0.05)
        me.rt.dispatched_at = time.time()
        sent.append(me.rt.dispatched_at)
        return ok(cmd)

    async def answered(before, label, patience, *, since):
        seen.append(since)
    plain = me.rt.executor.execute
    monkeypatch.setattr(me.rt.executor, "execute", lambda cmd, frame: act(cmd, frame) if cmd.verb == "click" else plain(cmd, frame))
    monkeypatch.setattr(me.rt.eyes, "answered", answered)
    run(me)
    assert seen and seen[0] == sent[0]


def test_without_the_listener_the_time_tells(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(hands, "_tap", None)
    monkeypatch.setattr(hands.time, "time", lambda: now[0])
    pointer(monkeypatch, [(0.0, 0.0)])
    last = [0.0]
    monkeypatch.setattr(mac, "user_acted_at", lambda: last[0])
    monkeypatch.setattr(hands, "_over_at", 0.0)
    hands.begin(); hands.starting()
    last[0] = 100.02  # its own click
    now[0] = 100.1; hands.over()
    assert not hands.taken()
    now[0], last[0] = 103.0, 102.0
    assert hands.taken()
    hands.begin()
    assert not hands.taken() and hands.pressed_since(101.0) and not hands.pressed_since(102.5)


def test_a_click_is_never_taken_for_the_letters_of_a_dictation(monkeypatch):
    now = time.time()
    for name, what in (("_tap", None), ("_over_at", 0.0), ("_typed_at", 0.0), ("_pressed_at", 0.0)):
        monkeypatch.setattr(hands, name, what)
    monkeypatch.setattr(mac, "user_acted_at", lambda: now)
    monkeypatch.setattr(mac, "clicked_at", lambda: now - 5)
    hands.typed()
    assert hands.last_press() == now - 5  # the last key was a letter of Ariel's
    monkeypatch.setattr(mac, "clicked_at", lambda: now - 0.01)
    assert hands.last_press() == now - 0.01


def test_a_program_that_is_waking_up_is_not_asked_again(monkeypatch):
    import ApplicationServices as ax
    asked = []
    monkeypatch.setattr(ax, "AXUIElementSetAttributeValue", lambda app, name, on: asked.append(name) or 0)
    monkeypatch.setattr(mac, "_browser", lambda pid: True)
    monkeypatch.setattr(mac, "_woken", {})
    monkeypatch.setattr(mac.time, "sleep", lambda s: None)
    assert mac.wake(1, again=True) and mac.wake(1, again=True) and mac.wake(1)
    assert asked == ["AXManualAccessibility", "AXEnhancedUserInterface"]
    mac._woken[1] = mac._woken[1][0] - 10, True
    assert mac.wake(1, again=True) and len(asked) == 4
    monkeypatch.setattr(ax, "AXUIElementSetAttributeValue", lambda app, name, on: asked.append(name) or -25204)  # just starting: it does not answer
    assert not mac.wake(2, again=True) and not mac.wake(2, again=True) and len(asked) == 6
    mac._woken[2] = mac._woken[2][0] - 1.5, False
    monkeypatch.setattr(ax, "AXUIElementSetAttributeValue", lambda app, name, on: asked.append(name) or 0)
    assert mac.wake(2, again=True) and len(asked) == 8  # a second later, not three
