"""The local API: who may use it, the settings, and a sentence from another program."""
import asyncio
import json
import signal
import time

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from skydive_agent.api import server
from skydive_agent.api.server import create_app
from skydive_agent.audio.asr import MockASR
from skydive_agent.config import AppConfig, LLMConfig, ServerConfig, VADConfig
from tests.fakes import Script

BRAIN, WS, EVIL = "http://127.0.0.1:8790", "ws://127.0.0.1:8790/v1/session", "https://evil.example"
SECRET, REAL = "sk-secret", "https://api.example.com/v1"


@pytest.fixture
def app(tmp_path):
    cfg = AppConfig(vad=VADConfig(backend="energy"), llm=LLMConfig(dialect="openai", base_url=REAL, model="m", api_key_value=SECRET))
    cfg.context.runs_dir = str(tmp_path)
    return create_app(cfg, asr=MockASR("x"))


def client(app, base=BRAIN): return TestClient(app, base_url=base)


# ---------------------------------------------------------------- who may use it

def test_a_web_page_cannot_change_where_the_words_and_the_key_go(app):
    body = json.dumps({"llm": {"base_url": "https://evil.example/v1", "model": "x"}})
    cfg = app.state.brain.cfg
    with client(app) as c:
        for headers in ({"Origin": EVIL}, {"Origin": "http://127.0.0.1:5555"}, {"Origin": "http://localhost:8790"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"}, {"Host": "evil.rebind.example:8790"}):
            assert c.post("/v1/config", content=body, headers={**headers, "Content-Type": "text/plain"}).status_code == 403, headers
        r = c.options("/v1/config", headers={"Origin": EVIL, "Access-Control-Request-Method": "POST"})
        assert r.status_code == 403 and "access-control-allow-origin" not in r.headers
        for path in ("/v1/input/text", "/v1/shutdown", "/v1/control/stop", "/v1/asr/models/select"):
            assert c.post(path, json={"text": "rm -rf ~"}, headers={"Origin": EVIL}).status_code == 403, path
        assert c.get("/v1/history", headers={"Sec-Fetch-Site": "same-site", "Sec-Fetch-Mode": "no-cors"}).status_code == 403
        for origin in (EVIL, "http://127.0.0.1:5555", "null"):
            with pytest.raises(WebSocketDisconnect) as refused, c.websocket_connect(WS, headers={"origin": origin}) as ws:
                ws.send_json({"type": "session.create", "data": {}})
            assert refused.value.code == 1008
    assert (cfg.llm.base_url, cfg.llm.api_key()) == (REAL, SECRET)


def test_programs_of_this_mac_may(app):
    with client(app) as c:
        assert c.get("/v1/config").json()["llm"] == {"dialect": "openai", "base_url": REAL, "model": "m", "has_api_key": True, "own": False}
        with c.websocket_connect(WS) as ws:
            ws.send_json({"type": "session.create", "data": {}})
            assert ws.receive_json()["type"] == "session.created" and c.get("/health").json()["state"] == "idle"
        for host in ("localhost:8790", "[::1]:8790"):
            assert c.get("/health", headers={"Host": host}).status_code == 200


def test_others_only_when_they_are_named(tmp_path):
    cfg = AppConfig(vad=VADConfig(backend="energy"), server=ServerConfig(allowed_origins=["http://localhost:5173"], allowed_hosts=["brain.lan"]))
    cfg.context.runs_dir = str(tmp_path)
    with client(create_app(cfg, asr=MockASR(""))) as c:
        assert c.post("/v1/config", json={}, headers={"Origin": "http://localhost:5173", "Sec-Fetch-Site": "same-site"}).status_code == 200
        assert c.post("/v1/config", json={}, headers={"Origin": "http://localhost:5174"}).status_code == 403
        assert c.get("/health", headers={"Host": "brain.lan:8790"}).status_code == 200


# ---------------------------------------------------------------- the settings

def test_only_what_is_given_changes(app):
    cfg = app.state.brain.cfg
    with client(app) as c:
        now = c.get("/v1/config").json()
        assert c.post("/v1/config", json={}).json() == now and c.post("/v1/config", content=b"nonsense").json() == now and c.post("/v1/config", json=[1]).json() == now
        after = c.post("/v1/config", json={"tts": {"enabled": True, "rate": 9, "voice": " Kyoko "}, "virtual_cursor": False, "capture": {"display_target": "2"}, "llm": {"model": "  big：model "}}).json()
        assert after["tts"] | {} == {**now["tts"], "enabled": True, "rate": 2.0, "voice": "Kyoko"} and after["virtual_cursor"] is False and after["capture"]["display_target"] == "2" and after["llm"]["model"] == "big:model"
        assert c.post("/v1/config", json={"tts": {"enabled": False, "rate": "x"}, "llm": 5}).json()["tts"]["enabled"] is False and cfg.tts.rate == 2.0


def test_a_key_stays_with_its_server(app):
    llm = app.state.brain.llm
    with client(app) as c:
        there = c.post("/v1/config", json={"llm": {"base_url": "https://other.example/v1"}}).json()["llm"]
        assert there["has_api_key"] is False and llm.cfg.base_url == "https://other.example/v1" and llm.cfg.api_key() is None
        c.post("/v1/config", json={"llm": {"api_key": "sk-other"}})
        c.post("/v1/config", json={"llm": {"base_url": REAL}})
        assert llm.cfg.api_key() == SECRET
        c.post("/v1/config", json={"llm": {"base_url": "https://other.example/v1"}})
        assert llm.cfg.api_key() == "sk-other"
        c.post("/v1/config", json={"llm": {"api_key": ""}})
        assert llm.cfg.api_key() is None  # cleared by hand stays cleared
        assert "sk-" not in c.get("/v1/config").text


@pytest.mark.parametrize("part", ["asr", "tts"])
def test_the_key_of_a_speech_service_stays_there_too(app, part):
    section = getattr(app.state.brain.cfg, part)
    with client(app) as c:
        c.post("/v1/config", json={part: {"endpoint": "https://one.example/v1", "api_key": "sk-one"}})
        assert section.api_key() == "sk-one"
        c.post("/v1/config", json={part: {"model": "other"}})
        assert section.api_key() == "sk-one"
        c.post("/v1/config", json={part: {"endpoint": "https://two.example/v1"}})
        assert section.api_key() is None
        c.post("/v1/config", json={part: {"endpoint": "https://one.example/v1", "api_key": "sk-one"}})
        assert section.api_key() == "sk-one"


def test_another_model_ends_what_the_one_before_was_doing(app):
    brain = app.state.brain
    with client(app) as c, c.websocket_connect(WS) as ws:
        ws.send_json({"type": "session.create", "data": {}})
        ws.receive_json()
        one = brain.ball()
        stopped = []

        async def note(reason):
            stopped.append(reason)
        one.runtime.stop_current = note
        before = brain.llm.cfg
        c.post("/v1/config", json={"llm": {"dialect": "claude", "base_url": "https://api.anthropic.com", "model": "claude-haiku-5-5"}})
        assert stopped == ["another_model"] and one.runtime.free.brain.claude and not before.claude  # who had asked the one before still has its settings


def test_the_model_on_this_mac_is_started_when_it_is_chosen(app, monkeypatch):
    """Logged in with Haiku chosen, nobody had started it."""
    woken = []

    async def wake(cfg):
        woken.append(cfg.model)
    monkeypatch.setattr(server, "wake", wake)
    with client(app) as c:
        woken.clear()
        c.post("/v1/config", json={"tts": {"enabled": True}})
        assert not woken
        c.post("/v1/config", json={"llm": {"dialect": "qwen4", "base_url": "http://127.0.0.1:8000/v1", "model": "q"}})
        assert woken == ["q"]


def test_what_was_said_to_the_model_at_home_goes_to_no_other(app):
    brain = app.state.brain
    with client(app) as c, c.websocket_connect(WS) as ws:
        ws.send_json({"type": "session.create", "data": {}})
        ws.receive_json()
        talk = brain.ball().runtime.free
        here = {"dialect": "qwen4", "base_url": "http://127.0.0.1:1/v1", "model": "q"}
        c.post("/v1/config", json={"llm": here})
        for to, left in (({"model": "q2"}, 1), ({"dialect": "claude", "base_url": "https://api.anthropic.com", "model": "claude-haiku-5-5"}, 0)):
            talk.turns, talk.asked = ["私事"], ("held", time.monotonic(), None)
            c.post("/v1/config", json={"llm": to})
            assert len(talk.turns) == left and (talk.asked is None) == (left == 0)


@pytest.mark.parametrize("way", ["/v1/asr/models/select", "/v1/config"])
def test_the_ear_can_be_changed_and_the_one_before_goes_on_meanwhile(app, monkeypatch, way):
    fetched, cfg = [], app.state.brain.cfg
    monkeypatch.setattr(server.models, "fetch", lambda name, folder="": fetched.append(name) or time.sleep(.1))
    with client(app) as c:
        names = [m["id"] if "id" in m else m["name"] for m in c.get("/v1/asr/models").json()["local_profiles"]]
        other = next(n for n in server.models.PROFILES if n != cfg.asr.local_profile)
        assert names and c.post("/v1/asr/models/select", json={"profile": "no such"}).status_code == 400
        before = cfg.asr.local_profile
        cfg.asr.mode = "http"
        c.post(way, json={"profile": other} if "select" in way else {"asr": {"mode": "local", "local_profile": other}})
        assert cfg.asr.local_profile == before and cfg.asr.mode == "http"
        time.sleep(.3)
        assert fetched == [other] and cfg.asr.local_profile == other and cfg.asr.mode == "local"


def test_the_old_ear_hears_while_the_new_one_loads(tmp_path, monkeypatch):
    import sys
    import threading
    from types import SimpleNamespace as NS

    started, release, loads = threading.Event(), threading.Event(), []

    def make(name):
        def load(**kw):
            loads.append(name)
            if name == "new":
                started.set()
                release.wait(2)
            stream = NS(accept_waveform=lambda *a: None, result=NS(text=name))
            return NS(create_stream=lambda: stream, decode_stream=lambda s: None)
        return load
    monkeypatch.setitem(sys.modules, "sherpa_onnx", NS(OfflineRecognizer=NS(from_sense_voice=make("old"), from_paraformer=make("new"))))
    monkeypatch.setattr(server.models, "fetch", lambda *a: tmp_path)
    cfg = AppConfig()
    cfg.asr.mode, cfg.asr.final_model = "local", ""
    brain = server.Brain(cfg)

    async def listen():
        hear = lambda: brain.asr.transcribe(bytes(3200), 16000)
        assert (await hear()).text == "old"
        brain.hear_with("paraformer-zh")
        try:
            assert await asyncio.to_thread(started.wait, 1)
            assert (await asyncio.wait_for(hear(), .5)).text == "old"
        finally:
            release.set()
            await asyncio.gather(*brain._jobs)
        assert (await hear()).text == "new" and loads == ["old", "new"]
    asyncio.run(listen())


def test_only_the_last_ear_that_really_loaded_is_kept_for_next_time(app, monkeypatch):
    brain, selected = app.state.brain, []
    before = brain.cfg.asr.local_profile

    class Ball:
        async def emit(self, kind, **data):
            if kind == "asr.selected":
                selected.append(data["profile"])

    brain.sessions["app"] = Ball()
    monkeypatch.setattr(server.models, "fetch", lambda *a: None)

    async def check():
        async def broken(*a):
            raise ValueError("bad model")
        monkeypatch.setattr(brain.asr, "prewarm", broken)
        brain.hear_with("whisper-small")
        await asyncio.gather(*brain._jobs)
        assert brain.cfg.asr.local_profile == before and not selected

        entered, release, loaded = asyncio.Event(), asyncio.Event(), []

        async def slow(name):
            loaded.append(name)
            if name == "whisper-small":
                entered.set()
                await release.wait()
            return brain.asr.local
        monkeypatch.setattr(brain.asr, "prewarm", slow)
        brain.hear_with("whisper-small")
        await asyncio.wait_for(entered.wait(), 1)
        assert brain.cfg.asr.local_profile == before and not selected
        brain.hear_with("paraformer-zh")
        brain.hear_with("paraformer-zh")  # Save asks for it too
        release.set()
        await asyncio.gather(*brain._jobs)
        assert loaded == ["whisper-small", "paraformer-zh"]
        assert brain.cfg.asr.local_profile == "paraformer-zh" and selected == ["paraformer-zh"]

    asyncio.run(check())


# ---------------------------------------------------------------- a sentence from another program

def test_a_sentence_goes_to_the_ball(app):
    brain = app.state.brain
    with client(app) as c:
        assert c.post("/v1/input/text", json={"text": "看看"}).status_code == 409 and c.post("/v1/input/text", json={"text": " "}).status_code == 400 and c.get("/health").json()["state"] == "no app"
        with c.websocket_connect(WS) as ws:
            ws.send_json({"type": "session.create", "data": {"mode": "dry-run"}})
            sid = ws.receive_json()["session"]
            one = brain.ball(sid)
            one.runtime.free.brain = Script("看过了。", "又看过了。")
            one.runtime.eyes.pull = lambda within=0: asyncio.sleep(0)
            from tests.fakes import frame
            one._shown = frame()
            assert c.post("/v1/input/text", json={"text": "看看", "session_id": sid}).json()["message"] == "看过了。"
            assert c.post("/v1/input/text", json={"text": "看看", "wait": False, "fence": "com.x"}).json() == {"status": "started"}
            assert c.post("/v1/input/text", json={"text": "看看", "session_id": "s_other"}).status_code == 409
            assert "看看" in c.get("/v1/history?lines=20").text and c.post("/v1/control/stop", json={}).json()["ok"]


def test_shutting_down_asks_first_when_an_app_is_connected(app, monkeypatch):
    rung = []
    monkeypatch.setattr(server.signal, "raise_signal", rung.append)
    with client(app) as c:
        with c.websocket_connect(WS) as ws:
            ws.send_json({"type": "session.create", "data": {}})
            ws.receive_json()
            assert c.post("/v1/shutdown", json={}).status_code == 409 and not rung
        assert c.post("/v1/shutdown", json={}).status_code == 200
        time.sleep(.2)
    assert rung == [signal.SIGINT]
