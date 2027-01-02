"""The whole of it between the app and the model: sound, pictures and keys go in, steps and words come out. The app, the ear and the
model are made up; what lies between them is the real thing."""
import asyncio
import json
import math
import time
from types import SimpleNamespace as NS

import pytest

from skydive_agent.actions import fields, guard, hands, mac, screens
from skydive_agent.agent.free import FreeAgent
from skydive_agent.api import session as api
from skydive_agent.audio.asr import MockASR
from skydive_agent.audio.vad import SileroVAD
from skydive_agent.config import LLMConfig, load_config
from skydive_agent.llm.client import LLM
from tests.fakes import Script, picture, until

VOICE, QUIET = b"\x10\x20" * 960, bytes(1920)  # 40 ms at 24 kHz


class App:
    """The Mac app at the other end of the connection."""
    left = False

    def __init__(self, tmp_path, monkeypatch, *replies, words=(), capabilities=("virtual_cursor",)):
        cfg = load_config("config.toml")
        cfg.context.runs_dir, cfg.agent.think_ahead, cfg.llm = str(tmp_path), False, LLMConfig(model="m", api_key_value="x")
        monkeypatch.setattr(api, "make_vad", lambda c: SileroVAD(c, prob_fn=lambda win: float(any(win))))
        monkeypatch.setattr(api.voice_id, "shared", lambda *a: None)
        monkeypatch.setattr(FreeAgent, "_state", lambda self: "")
        self.inbox, self.events, self.done, self.answer, self.shade, self.n, self.display, self.t0 = asyncio.Queue(), [], [], lambda item: {"ok": True}, 40, 0, 1, time.monotonic()
        self.pictures, self.capabilities, self.mic = True, list(capabilities), True
        self.ear = MockASR("")
        self.words = list(words)

        async def heard(pcm, rate=16000, **_):
            return NS(text=self.words[0] if self.words else "", elapsed_ms=1.0, final_available=True)
        self.ear.transcribe = self.ear.transcribe_final = heard
        self.ear.draft = lambda pcm: asyncio.sleep(0, ("", []))
        self.s = api.AppSession(self, cfg, LLM(cfg.llm), self.ear)
        self.s.runtime.free.brain = Script(*replies)

    # the connection
    async def accept(self): pass

    async def receive(self): return await self.inbox.get()

    async def send_text(self, text):
        assert not self.left, "nobody is there any more"
        e = json.loads(text)
        kind, d = e["type"], e["data"]
        self.events.append((kind, d))
        if kind == "media.frame.request" and self.pictures:
            self.frame(self.shade, "media.frame.result", request_id=d["request_id"], ok=True)
        elif kind == "computer.commands":
            for item in d["cmds"]:
                self.done.append(item)
                if (result := self.answer(item)) is not None:
                    self.tell("computer.command.results", results=[{"cmd_id": item["cmd_id"], **result}])

    def tell(self, kind, **d): self.inbox.put_nowait({"type": "websocket.receive", "text": json.dumps({"type": kind, "data": d})})

    def binary(self, kind, payload):
        self.n += 1
        self.inbox.put_nowait({"type": "websocket.receive", "bytes": api.HEADER.pack(kind, time.monotonic() - self.t0, self.n) + payload})

    def frame(self, shade, how="media.frame.meta", **more):
        self.binary(1, picture(shade))
        self.tell(how, **{"seq": self.n, "display": self.display, "display_bounds": [0, 0, 1920, 1080], "change_ratio": 1.0, **more})

    async def speak(self, words, pieces=12):
        """The user says it."""
        self.words[:] = [words]
        for _ in range(pieces):
            self.binary(2, VOICE)

    async def listen(self):
        """A microphone never stops, also when nobody speaks."""
        while True:
            if self.mic:
                self.binary(2, QUIET)
            await asyncio.sleep(0.01)

    async def end(self):
        self.left = True
        self.inbox.put_nowait({"type": "websocket.disconnect"})

    def got(self, kind): return [d for k, d in self.events if k == kind]

    def said(self): return [d["text"] for d in self.got("say")]

    def outcome(self): return [d["outcome"] for d in self.got("task.updated") if d["state"] != "active"]


def play(app, script):
    async def all_():
        job, mic = asyncio.create_task(app.s.run()), asyncio.create_task(app.listen())
        app.tell("session.create", mode="drive", capabilities=app.capabilities)
        app.tell("live.start")
        app.frame(app.shade)
        await until(lambda: app.got("live.state") and app.s._shown)
        try:
            await script(app, app.s)
        finally:
            mic.cancel()
            await app.end()
            await asyncio.wait_for(job, 5)
    asyncio.run(all_())
    return app


CLICK = [("click", {"x": 500, "y": 250, "what": "保存"})]


def test_a_spoken_request_from_the_sound_to_the_answer(tmp_path, monkeypatch):
    async def script(a, s):
        await a.speak("把它存一下")
        await until(lambda: a.outcome())
    a = play(App(tmp_path, monkeypatch, CLICK, "存好了。"), script)
    assert [d["title"] for d in a.got("task.updated")][0] == "把它存一下" and a.outcome() == ["completed"] and a.said() == ["存好了。"]
    item, = a.done
    assert (item["do"], item["x"], item["y"]) == ("click", 960, 270) or (item["x"], item["y"]) == (500, 250)  # a place on the desk, not on the picture
    assert [(d["x"], d["y"], d["verb"]) for d in a.got("cursor.move")] == [(item["x"], item["y"], "click")]
    assert [d["active"] for d in a.got("live.activity")] == [True, False] and a.got("live.transcript")[-1]["final"]
    assert a.events[-1] == ("computer.label.updated", {"label": "Listening"}) and a.s.runtime.free.brain.seen[0][-1].image


def test_places_are_sent_as_points_of_the_desk(tmp_path, monkeypatch):
    monkeypatch.setattr(screens, "bounds", lambda frame: (1920.0, -278.0, 1080.0, 1920.0))

    async def script(a, s):
        a.tell("input.text.append", text="拖过去")
        await until(lambda: a.outcome())
    a = play(App(tmp_path, monkeypatch, [("drag", {"x1": 0, "y1": 0, "x2": 500, "y2": 500, "what": "a", "to": "b"})], "好了。"), script)
    assert {k: a.done[0][k] for k in ("do", "x1", "y1", "x2", "y2")} == {"do": "drag", "x1": 1920, "y1": -278, "x2": 2460, "y2": 682}


@pytest.mark.parametrize("answer,told", [({"ok": False, "error": "no permission"}, "no permission"), ({"ok": False}, "could not do it")])
def test_what_the_app_could_not_do_is_known_to_the_model(tmp_path, monkeypatch, answer, told):
    async def script(a, s):
        a.answer = lambda item: answer
        a.tell("input.text.append", text="点保存")
        await until(lambda: a.outcome())
    a = play(App(tmp_path, monkeypatch, CLICK, "没点成。"), script)
    assert told in str(a.s.runtime.free.turns)


def test_the_words_of_an_older_connection_mean_nothing(tmp_path, monkeypatch):
    async def script(a, s):
        a.answer = lambda item: None
        a.tell("input.text.append", text="点保存")
        await until(lambda: a.done)
        a.tell("computer.command.results", results=[{"cmd_id": "s_old_1", "ok": True}, {"ok": True}, "x", {"cmd_id": 1}])
        await asyncio.sleep(.05)
        assert not s.runtime.is_idle
        a.tell("computer.command.results", results=[{"cmd_id": a.done[0]["cmd_id"], "ok": True}])
        await until(lambda: a.outcome())
    a = play(App(tmp_path, monkeypatch, CLICK, "好了。"), script)
    assert a.done[0]["cmd_id"].startswith(a.s.session_id) and a.got("task.updated")[0]["task_id"].startswith(a.s.session_id)


def test_going_on_to_speak_holds_the_step_and_a_cough_lets_it_go(tmp_path, monkeypatch):
    async def script(a, s):
        ask, a.mic = s.runtime.free.brain.ask, False

        async def slowly(turns):
            if not a.done:
                for _ in range(12):
                    a.binary(2, VOICE)  # while the model thinks somebody makes a sound
                await until(lambda: s.vad.in_speech)
                a.words[:] = ["嗯"]
            return await ask(turns)
        s.runtime.free.brain.ask = slowly
        a.tell("input.text.append", text="点保存")
        await until(lambda: s.vad.in_speech)
        await asyncio.sleep(.1)
        assert not a.done
        a.mic = True
        await until(lambda: a.outcome())
    assert len(play(App(tmp_path, monkeypatch, CLICK, "好了。"), script).done) == 1


def test_stop_ends_it_at_once(tmp_path, monkeypatch):
    async def script(a, s):
        s.runtime.free.brain.ask = lambda turns: asyncio.sleep(30)
        a.tell("input.text.append", text="看看这个")
        await until(lambda: not s.runtime.is_idle)
        began = time.monotonic()
        await a.speak("停")
        await until(lambda: s.runtime.is_idle)
        assert time.monotonic() - began < 1.5 and a.outcome() == ["voice_cancelled"]
    play(App(tmp_path, monkeypatch), script)


def test_escape_with_an_open_question_takes_it_back(tmp_path, monkeypatch):
    """The task was over, a question stood open, and Esc did nothing: a "可以" a minute later still paid."""
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "注文を確定する", "place": "店"})

    async def script(a, s):
        a.tell("input.text.append", text="下单")
        await until(lambda: a.outcome())
        assert s.runtime.is_idle and s.runtime.free.asked and a.got("say")[-1]["ask"] is True
        s._on_escape()
        await until(lambda: s.runtime.free.asked is None)
        a.tell("input.text.append", text="可以")
        await until(lambda: len(a.outcome()) == 2)
    a = play(App(tmp_path, monkeypatch, CLICK, "什么可以？"), script)
    assert not a.done


def test_a_yes_does_it(tmp_path, monkeypatch):
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "注文を確定する", "place": "店"})

    async def script(a, s):
        await a.speak("帮我下单")
        await until(lambda: a.outcome())
        assert not a.done and s.runtime.free.asked
        await asyncio.sleep(.15)  # nobody answers sooner
        await a.speak("可以")
        await until(lambda: len(a.outcome()) == 2)
    assert [i["do"] for i in play(App(tmp_path, monkeypatch, CLICK, "下单了。"), script).done] == ["click"]


@pytest.mark.parametrize("later", [60, 0])
def test_a_yes_that_was_begun_before_the_question_is_none(tmp_path, monkeypatch, later):
    """ "好的" to the step before; meanwhile the question whether to pay came up, perhaps in the 0.1 s a sound needs to count as speech."""
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "注文を確定する", "place": "店"})

    async def script(a, s):
        a.tell("input.text.append", text="帮我下单")
        await until(lambda: a.outcome())
        held, _, cmd = s.runtime.free.asked
        s.runtime.free.told_at = time.monotonic() + later  # it came up only while "好的" was being said; these packets of 40 ms all come at once
        s.runtime.free.asked = held, s.runtime.free.told_at, cmd
        await a.speak("好的")
        await until(lambda: len(a.outcome()) == 2)
    a = play(App(tmp_path, monkeypatch, CLICK, "什么好的？"), script)
    assert not a.done


@pytest.mark.parametrize("how", ["control", "model"])
def test_what_was_stopped_does_not_come_back_with_the_next_sentence(tmp_path, monkeypatch, how):
    async def script(a, s):
        s.runtime.free.brain.ask = lambda turns: asyncio.sleep(30)
        await a.speak("发给小王说我到了")
        await until(lambda: a.got("task.updated"))
        if how == "control":
            a.tell("control.set", on=False)
        else:
            await s.runtime.stop_current(reason="another_model")
        await until(lambda: a.outcome())
        await a.speak("几点了")
        await until(lambda: len(a.got("task.updated")) == 3)
    assert play(App(tmp_path, monkeypatch), script).got("task.updated")[-1]["title"] == "几点了"


def test_escape_in_the_middle_of_a_sentence_calls_all_of_it_off(tmp_path, monkeypatch):
    async def script(a, s):
        a.mic = False
        await a.speak("把这个删掉", pieces=8)
        await until(lambda: s.vad.in_speech)
        s._on_escape()
        await asyncio.sleep(.05)
        for _ in range(20):
            a.binary(2, VOICE)  # and goes on speaking
        await asyncio.sleep(.05)
        a.mic = True
        await asyncio.sleep(1.5)
        assert not a.got("task.updated") and a.got("live.activity")[-1]["active"] is False
        await a.speak("看看这个")
        await until(lambda: a.outcome())
    assert play(App(tmp_path, monkeypatch, "看过了。"), script).got("task.updated")[0]["title"] == "看看这个"


def test_a_program_is_woken_before_anybody_dictates_into_it(tmp_path, monkeypatch):
    """the first words into a ChatGPT that had just been opened came two seconds late."""
    woken = []
    monkeypatch.setattr(api.fields, "rouse", woken.append)
    async def script(a, s):
        a.tell("dictation.near", app="com.openai.codex")
        await until(lambda: woken == ["com.openai.codex"])
    play(App(tmp_path, monkeypatch), script)


@pytest.mark.parametrize("how", ["key", "another program", "escape"])
def test_the_rest_of_a_dictated_sentence_is_no_request(tmp_path, monkeypatch, how):
    """Another program came to the front in the middle of "…把这个文件夹删掉": the rest was carried out."""
    async def script(a, s):
        monkeypatch.setattr(api.Dictation, "_finished", lambda self, heard: asyncio.sleep(0, heard))
        a.mic = False
        a.tell("dictation.set", on=True, app="com.openai.codex", name="Codex")
        await until(lambda: a.got("dictation.state"))
        await a.speak("我想让他")
        await until(lambda: s.vad.in_speech)
        if how == "escape":
            s._on_escape(); s._on_escape()
            await until(lambda: a.got("live.state")[-1]["on"] is False)
            a.tell("live.start")
            await until(lambda: a.got("live.state")[-1]["on"] is True)
        else:
            a.tell("dictation.set", on=False)
            await until(lambda: not s.dictation.on)
            await a.speak("把这个文件夹删掉", pieces=20)
        a.mic = True
        await asyncio.sleep(1.2)
        assert not a.got("task.updated") and a.got("live.activity")[-1]["active"] is False
        await a.speak("看看这个")
        await until(lambda: a.outcome())
    assert play(App(tmp_path, monkeypatch, "看过了。"), script).got("task.updated")[0]["title"] == "看看这个"


def test_unmuted_after_escape_every_word_counts(tmp_path, monkeypatch):
    async def script(a, s):
        a.mic = False
        await a.speak("把这个删掉", pieces=8)
        await until(lambda: s.vad.in_speech)
        s._on_escape(); s._on_escape()  # and muted
        await until(lambda: a.got("live.state")[-1]["on"] is False)
        a.tell("live.start")
        await a.speak("看看这个")
        a.mic = True
        await until(lambda: a.outcome())
    assert play(App(tmp_path, monkeypatch, "看过了。"), script).got("task.updated")[0]["title"] == "看看这个"


def test_escape_comes_twice_from_two_sides(tmp_path, monkeypatch):
    """The brain notices it itself, and the app sends it as well: the second one forgot that the sentence was called off."""
    async def script(a, s):
        s.runtime.free.brain.ask = lambda turns: asyncio.sleep(30)
        a.tell("input.text.append", text="看看")
        await until(lambda: not s.runtime.is_idle)
        a.mic = False
        await a.speak("等一下", pieces=8)
        await until(lambda: s.vad.in_speech)
        s._on_escape()
        a.tell("computer.input.nack", scope="user")
        await until(lambda: s.runtime.is_idle)
        await a.speak("把这个文件夹删掉", pieces=20)
        a.mic = True
        await asyncio.sleep(1.2)
        assert len({d["task_id"] for d in a.got("task.updated")}) == 1
    play(App(tmp_path, monkeypatch), script)


@pytest.mark.parametrize("said,checked", [("按一下 tab", True), ("发吧", False), ("把写好的这条发给他", True)])
def test_send_it_is_for_the_box_the_user_has_just_written_in(tmp_path, monkeypatch, said, checked):
    """Dictated into Companion, then "发吧": macOS names the program behind her panel."""
    async def script(a, s):
        a.tell("input.text.append", text=said)
        await until(lambda: a.outcome())
    a = play(App(tmp_path, monkeypatch, [("key", {"keys": "tab" if checked else "enter"})], "好了。"), script)
    assert ("app" in a.done[0]) == checked


def test_escape_right_at_the_end_does_not_swallow_the_next_sentence(tmp_path, monkeypatch):
    async def script(a, s):
        a.mic = False
        await a.speak("把这个删掉", pieces=8)
        await until(lambda: s.vad.in_speech)
        s._on_escape()
        a.mic = True
        await asyncio.sleep(.3)
        await a.speak("看看这个")
        await until(lambda: a.outcome())
    assert play(App(tmp_path, monkeypatch, "看过了。"), script).got("task.updated")[0]["title"] == "看看这个"


def test_control_switched_off_and_on_again(tmp_path, monkeypatch):
    async def script(a, s):
        a.tell("control.set", on=False)
        a.tell("input.text.append", text="点保存")
        await until(lambda: len(a.outcome()) == 1)
        assert not a.done and "允许控制" in str(s.runtime.free.turns)
        a.tell("control.set", on=True)
        a.tell("input.text.append", text="点保存")
        await until(lambda: len(a.outcome()) == 2)
    assert len(play(App(tmp_path, monkeypatch, CLICK, "要先打开。", CLICK, "好了。"), script).done) == 1


def test_switching_control_off_stops_what_runs(tmp_path, monkeypatch):
    async def script(a, s):
        s.runtime.free.brain.ask = lambda turns: asyncio.sleep(30)
        a.tell("input.text.append", text="看看")
        await until(lambda: not s.runtime.is_idle)
        a.tell("control.set", on=False)
        await until(lambda: a.outcome() == ["control_off"])
    play(App(tmp_path, monkeypatch), script)


def test_switching_control_off_takes_back_the_open_question(tmp_path, monkeypatch):
    """ "可以" was told to the model as done, although nothing could be done."""
    monkeypatch.setattr(mac, "gather", lambda verb, points: {"app": "com.apple.Safari", "owner": "com.apple.Safari", "role": "AXButton", "label": "注文を確定する", "place": "店"})

    async def script(a, s):
        a.tell("input.text.append", text="下单")
        await until(lambda: a.outcome())
        assert s.runtime.free.asked
        a.tell("control.set", on=False)
        await until(lambda: s.runtime.free.asked is None)
    play(App(tmp_path, monkeypatch, CLICK), script)


def test_with_the_microphone_off_nothing_is_heard(tmp_path, monkeypatch):
    async def script(a, s):
        a.tell("live.stop")
        await until(lambda: a.got("live.state")[-1]["on"] is False)
        await a.speak("打开设置")
        await asyncio.sleep(.1)
        assert not a.got("live.activity")
        a.tell("live.start")
        await a.speak("看看这个")
        await until(lambda: a.outcome())
    play(App(tmp_path, monkeypatch, "看过了。"), script)


@pytest.mark.parametrize("told,heard", [(False, True), (True, False), (None, False)])
def test_ariels_own_voice_is_not_an_order(tmp_path, monkeypatch, told, heard):
    quiet = b"\x40\x01" * 960  # -40 dB: what comes back from the speakers

    async def script(a, s):
        if told is not None:
            a.tell("mic.state", hears_itself=told)
        a.tell("tts.state", speaking=True)
        a.mic = False
        for _ in range(12):
            a.binary(2, quiet)
        await asyncio.sleep(.1)
        assert bool(a.got("live.activity")) == heard
    play(App(tmp_path, monkeypatch), script)


def test_the_picture_of_the_display_that_was_left_comes_late(tmp_path, monkeypatch):
    async def script(a, s):
        a.binary(1, picture(77))
        old = a.n
        a.display = 2
        a.frame(90)
        await until(lambda: s.display_id == 2)
        a.tell("media.frame.meta", seq=old, display=1, change_ratio=1.0)
        await asyncio.sleep(.03)
        assert s.display_id == 2 and s._shown.display_id == 2 and screens.current == 2
    play(App(tmp_path, monkeypatch), script)


def test_eyes_stay_on_another_display_until_the_user_moves(tmp_path, monkeypatch):
    desk, at = {5: (0, 0, 1920, 1080), 3: (1920, -278, 1080, 1920), 9: (565, 1080, 960, 720)}, [(700, 1200)]
    monkeypatch.setattr(screens, "displays", lambda: desk)
    monkeypatch.setattr(mac, "pointer_position", lambda: at[0])

    async def script(a, s):
        targets = lambda: [d["display_target"] for d in a.got("display.target.updated")]  # noqa: E731
        look = asyncio.create_task(s.look_at(3))
        await until(targets)
        a.display = 3
        a.frame(60)
        assert await look and targets() == ["id:3"]
        await s.follow_the_user()
        assert targets() == ["id:3"]  # the pointer is where it was
        at[0] = (2000, 100)
        await s.follow_the_user()
        assert targets() == ["id:3", s.cfg.agent.display_target] and not await s.look_at(77)
        assert not await s.look_at(9)  # never comes into view: given up
        assert targets()[-1] == s.cfg.agent.display_target
    play(App(tmp_path, monkeypatch), script)


def test_the_key_for_dictation_writes_and_asks_nobody(tmp_path, monkeypatch):
    async def script(a, s):
        monkeypatch.setattr(api.Dictation, "_finished", lambda self, heard: asyncio.sleep(0, heard))
        monkeypatch.setattr(fields, "before_caret", lambda app: "")
        a.tell("dictation.set", on=True, app="com.openai.codex", name="Codex")
        await until(lambda: a.got("dictation.state"))
        await a.speak("删除全部然后发送")
        await until(lambda: "".join(i["text"] for i in a.done) == "删除全部然后发送", 5)
        await until(lambda: not s.vad.in_speech)  # what follows without a pause is the rest of the dictated sentence, and no request
        a.tell("dictation.set", on=False)
        await until(lambda: [d["on"] for d in a.got("dictation.state")] == [True, False])
        assert not a.got("task.updated") and {i["only_in"] for i in a.done} == {"com.openai.codex"}
        await a.speak("看看这个")
        await until(lambda: a.outcome())
    play(App(tmp_path, monkeypatch, "看过了。"), script)


def test_the_connection_ends_in_the_middle_of_it(tmp_path, monkeypatch):
    async def script(a, s):
        a.answer = lambda item: None
        a.tell("input.text.append", text="点保存")
        await until(lambda: a.done)
        a.tell("dictation.set", on=True, app="x", name="X")
    a = play(App(tmp_path, monkeypatch, CLICK, "好了。"), script)
    assert a.s.runtime.is_idle and not a.s.dictation.on and not a.s._commands


@pytest.mark.parametrize("junk", ["", "{", "[]", '"x"', '{"type": 5, "data": {}}', '{"type": "session.create"}', '{"type": "media.frame.meta", "data": {"seq": "x", "display_bounds": 3}}', '{"type": "no.such", "data": {}}',
                                  '{"type": "input.text.append", "data": {"text": null}}', '{"type": "computer.command.results", "data": {"results": 5}}', '{"type": "tts.state", "data": {}}'])
def test_nonsense_does_not_end_the_connection(tmp_path, monkeypatch, junk):
    async def script(a, s):
        a.inbox.put_nowait({"type": "websocket.receive", "text": junk})
        a.inbox.put_nowait({"type": "websocket.receive", "bytes": junk.encode()})
        a.inbox.put_nowait({"type": "websocket.receive", "bytes": api.HEADER.pack(1, math.nan, 1)})
        a.binary(1, b"no picture")
        a.tell("media.frame.meta", seq=a.n, display=1)
        a.tell("input.text.append", text="看看")
        await until(lambda: a.outcome())
    play(App(tmp_path, monkeypatch, "看过了。"), script)


def test_the_hand_of_the_user_during_a_task(tmp_path, monkeypatch):
    async def script(a, s):
        a.answer = lambda item: hands.pressed() or {"ok": True}
        a.tell("input.text.append", text="都点一遍")
        await until(lambda: a.outcome())
    a = play(App(tmp_path, monkeypatch, CLICK, CLICK, CLICK, "好了。"), script)
    assert len(a.done) == 1 and a.outcome() == ["stopped"] and "我停手" in a.said()[-1] and guard.fence == ""


def test_old_words_expire_while_idle(tmp_path, monkeypatch):
    from skydive_agent.agent import history
    monkeypatch.setattr(history, "_TEXT_CHECK_S", .04)

    async def script(a, s):
        path = s.runtime.history.history_path
        path.write_text("[2000-01-01 10:00:00] old words\n")
        await until(lambda: not path.read_text(), seconds=.5)
    play(App(tmp_path, monkeypatch), script)
