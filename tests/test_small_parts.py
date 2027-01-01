"""Settings, what is kept on disk, the second ear, reading aloud, and that nothing is reported to anybody."""
import asyncio
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from skydive_agent.agent.history import HistoryStore, Keep
from skydive_agent.audio import final_asr, models
from skydive_agent.audio.asr import ASR
from skydive_agent.audio.tts import Speaker, shown, spoken, synthesize
from skydive_agent.config import ASRConfig, TTSConfig, load_config
from skydive_agent.local_words import join_speech
from skydive_agent.types import ScreenFrame


# ---------------------------------------------------------------- settings

def test_an_older_file_still_works_and_the_environment_counts_more(tmp_path, monkeypatch):
    (tmp_path / "config.toml").write_text('[llm]\nmodel = "a"\nno_such_key = 1\n[old_section]\nx = 1\n[tts]\nenabled = true\nrate = 1.5\n[voice_id]\nme = "me.json"\n[agent]\nfree = true\n')
    (tmp_path / ".env.local").write_text("# mine\nexport ARIEL_TEST_KEY='from the file'\n")
    monkeypatch.setenv("SKYDIVE_TTS_ENABLED", "false"), monkeypatch.setenv("ARIEL_TEST_KEY", "")
    monkeypatch.delenv("ARIEL_TEST_KEY")
    cfg = load_config(tmp_path / "config.toml")
    assert cfg.llm.model == "a" and cfg.tts.enabled is False and cfg.tts.rate == 1.5 and cfg.voice_id.me == str(tmp_path / "me.json") and os.environ.pop("ARIEL_TEST_KEY") == "from the file"
    assert Path(cfg.context.runs_dir).is_absolute()


def test_it_starts_in_a_folder_that_is_gone(tmp_path, monkeypatch):
    def gone():
        raise FileNotFoundError(2, "No such file or directory")
    monkeypatch.setattr(Path, "cwd", staticmethod(gone))
    assert Path(load_config(None).context.runs_dir).is_absolute() and models.folder_of("sensevoice-small").is_absolute()


def test_the_settings_in_use():
    cfg = load_config(Path(__file__).parents[1] / "config.toml")
    assert cfg.asr.language == "" and cfg.vad.backend == "silero" and cfg.voice_id.me and not cfg.agent.dry_run


# ---------------------------------------------------------------- what is kept

def shot(n, size=9): return ScreenFrame(b"x" * size, 64, 48, n, 1_700_000_000.0 + n)


def left(store): return sorted(int(p.name[4:8]) for p in store.frames_dir.glob("seq_*"))


def test_old_words_go_and_the_last_days_stay(tmp_path):
    line = lambda days, what: f"[{datetime.fromtimestamp(time.time() - days * 86400).strftime('%Y-%m-%d %H:%M:%S.000')}] {what}\n"  # noqa: E731
    path = tmp_path / "t" / "history.txt"
    path.parent.mkdir()
    old = "=== SKYDIVE-AGENT SESSION desktop STARTED AT 2026-01-02 16:55:20.011 ===\n" + line(9, "[USER:voice] 很久以前") + "接着上一行\n" + line(8, "[ACTION step=1]") + "  - [2026-12-27 16:55:21.000] type 旧的\n"
    new = line(6, "[USER:voice] 前几天") + "  - 它的下一行\n" + line(.1, "[USER:voice] 刚才")
    path.write_text(old + new, encoding="utf-8")
    store = HistoryStore(tmp_path, "t", Keep(text_s=7 * 86400))
    text = path.read_text(encoding="utf-8")
    assert text.startswith(new) and "很久" not in text and "旧的" not in text and len(text.splitlines()) == 4 and not path.with_name("history.new.txt").exists()
    store.log_user_input("现在", source="voice")
    assert "现在" in store.read_tail(1)
    path.write_text(old, encoding="utf-8")
    assert "很久" in HistoryStore(tmp_path, "t").read_tail()  # 0 days: for ever
    HistoryStore(tmp_path, "t", Keep(text_s=86400))
    assert "很久" not in path.read_text(encoding="utf-8")


def test_the_log_begins_anew_every_day_and_old_ones_go(tmp_path):
    """In a program of its own, with stdout and stderr on the log as the app starts it."""
    log, code = tmp_path / "brain.log", """
import os, sys, time
from pathlib import Path
from skydive_agent import logs
log = Path(sys.argv[1]); day = 86400
print("first", flush=True)
assert logs.turn_over(log, 7) is False
assert logs.turn_over(log, 7, time.time() + day) is True
print("second", flush=True); os.system("echo child"); print("error", file=sys.stderr, flush=True)
old = log.with_name("brain-2026-01-01.log"); old.write_text("x"); os.utime(old, (1, 1)); other = log.with_name("notes.log"); other.write_text("y"); os.utime(other, (1, 1))
assert logs.turn_over(log, 7) is False and not old.exists() and other.exists()
assert logs.keep(log, 0) is None and logs.keep(other, 7) is None and logs.keep(log, 7) is not None
"""
    with log.open("ab") as out:
        done = subprocess.run([sys.executable, "-B", "-c", code, str(log)], stdout=out, stderr=out, env={**os.environ, "PYTHONPATH": "src"})
    assert done.returncode == 0, log.read_text()
    aside = [p for p in tmp_path.glob("brain-*.log")]
    assert log.read_text() == "second\nchild\nerror\n" and len(aside) == 1 and aside[0].read_text() == "first\n"
    assert log.stat().st_mode & 0o777 == 0o600


def test_old_screenshots_go_and_the_newest_stay(tmp_path):
    many = HistoryStore(tmp_path, "count", Keep(files=10, size=0, least=3))
    for n in range(1, 12):
        many.save_frame(shot(n))
    assert left(many) == list(range(4, 12)) and all(f"seq={n} " in many.history_path.read_text() for n in range(1, 12))
    large = HistoryStore(tmp_path, "size", Keep(files=0, size=1000, least=2))
    for n in range(1, 7):
        large.save_frame(shot(n, 300))
    assert left(large) == [5, 6]
    few = HistoryStore(tmp_path, "least", Keep(files=1, size=0, least=4))
    for n in range(1, 8):
        few.save_frame(shot(n))
    assert left(few) == [4, 5, 6, 7]


def test_what_is_old_goes_by_its_age_and_other_files_stay(tmp_path):
    store = HistoryStore(tmp_path, "age", Keep(files=0, size=0, age_s=60, least=2))
    for n in range(1, 6):
        store.save_frame(shot(n))
        os.utime(next(store.frames_dir.glob(f"seq_{n:04d}_*")), (1000 + n, 1000 + n))
    (store.frames_dir / "notes.txt").write_text("mine")
    assert store.prune(now=1062.5) == 2 and left(store) == [3, 4, 5]
    assert store.prune(now=9e9) == 1 and left(store) == [4, 5] and (store.frames_dir / "notes.txt").exists()
    assert HistoryStore(tmp_path, "age").last_frame_seq == 5


def test_a_full_disk_stops_nothing(tmp_path, monkeypatch, capsys):
    store = HistoryStore(tmp_path, "t")

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_bytes", full), monkeypatch.setattr(Path, "open", full)
    store.save_frame(shot(1))
    store.log_user_input("好", source="text")
    assert "not kept" in capsys.readouterr().out


# ---------------------------------------------------------------- the second ear

WORKER = """import json,sys
print(json.dumps({"ready": True}),flush=True)
i=sys.stdin.buffer
n=0
while l:=i.readline():
    r=json.loads(l); i.read(r["bytes"]); n+=1
    if n==2: sys.exit(1)
    print(json.dumps({"text":"打开 Claude Code"}),flush=True)
"""


def test_the_second_ear_breaks_and_comes_back(tmp_path, monkeypatch):
    (tmp_path / "w.py").write_text(WORKER)
    monkeypatch.setattr(final_asr, "_WORKER", tmp_path / "w.py")

    async def run():
        ear = final_asr.FinalASR(Path(sys.executable), tmp_path)
        ear.start()

        async def once_ready():
            for _ in range(200):
                if answer := await ear.request(b"xx"):
                    return answer["text"]
                await asyncio.sleep(.02)
        try:
            return await ear.request(b"xx"), await once_ready(), await ear.request(b"xx"), await once_ready()
        finally:
            await ear.aclose()
    assert asyncio.run(run()) == ({}, "打开 Claude Code", {}, "打开 Claude Code")  # not loaded yet; heard; it dies over this one; back again


def test_a_second_ear_that_is_stuck_makes_nobody_wait_for_ever(tmp_path, monkeypatch):
    """It reads nothing any more, so a long sentence does not even fit into the pipe: everybody after it would have waited."""
    (tmp_path / "w.py").write_text("import json, time\nprint(json.dumps({'ready': True}), flush=True)\ntime.sleep(60)\n")
    monkeypatch.setattr(final_asr, "_WORKER", tmp_path / "w.py")

    async def run():
        ear = final_asr.FinalASR(Path(sys.executable), tmp_path)
        ear.start()
        while not ear._ready:
            await asyncio.sleep(.02)
        try:
            return await asyncio.wait_for(ear.request(bytes(32000 * 6)), 5)
        finally:
            await ear.aclose()
    assert asyncio.run(run()) == {}


def test_a_service_for_the_ear():
    seen = []

    async def server(req):
        seen.append(req)
        return httpx.Response(200, json={"text": "问一下cloud"})
    ear = ASR(ASRConfig(mode="http", endpoint="https://ear.example/v1/audio/transcriptions", model="m", api_key_value="k"))
    ear._way._http = httpx.AsyncClient(transport=httpx.MockTransport(server))
    assert asyncio.run(ear.transcribe(b"\0\0" * 1600, 16000)).text == "问一下Claude" and seen[0].headers["authorization"] == "Bearer k" and ear.name == "http:m"


# ---------------------------------------------------------------- reading aloud

def test_what_is_shown_and_what_is_read():
    assert shown("好了。\n\n") and "**" not in spoken("**好了**，见 `main.py`") and len(spoken("字" * 2000)) <= 421


def test_reading_goes_to_the_app_and_stops_when_spoken_to():
    sent = []

    async def emit(kind, **d):
        sent.append((kind, d))

    async def run():
        cfg = TTSConfig(enabled=False)
        voice = Speaker(lambda: cfg, emit)
        await voice.say("不读")
        assert not sent
        cfg.enabled = True
        await voice.say("读这句")
        await asyncio.sleep(.02)
        assert sent[-1][0] == "tts.speak"
        voice.told(True)
        assert voice.speaking
        await voice.stop("new_input")
        assert sent[-1][0] == "tts.stop" and not voice.speaking
    asyncio.run(run())


def test_a_voice_from_a_service():
    async def server(req):
        return httpx.Response(200, content=b"RIFFxxxx", headers={"content-type": "audio/wav"})
    cfg = TTSConfig(enabled=True, mode="http", endpoint="https://voice.example/v1/audio/speech", model="v", api_key_value="k")
    audio, kind = asyncio.run(synthesize("好", cfg, httpx.AsyncClient(transport=httpx.MockTransport(server))))
    assert audio == b"RIFFxxxx" and "wav" in kind


def test_nothing_is_reported_to_microsoft():
    pytest.importorskip("onnxruntime")
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    # What it does not read cannot be seen from outside, so look for the store it keeps its reports in.
    code = ("import os, subprocess, skydive_agent, onnxruntime\n"
            "assert os.environ['ORT_DISABLE_TELEMETRY'] == '1'\n"
            "onnxruntime.SessionOptions()\n"
            "held = subprocess.run(['lsof', '-p', str(os.getpid())], capture_output=True, text=True).stdout\n"
            "assert 'onnxruntime.db' not in held\n")
    subprocess.run([sys.executable, "-c", code], env=env, check=True, timeout=60)


def test_rotation_leaves_copies_and_links_alone(tmp_path):
    from skydive_agent import logs
    log = tmp_path / "brain.log"
    log.touch()
    own = {"brain-2026-01-10.log", "brain-2026-01-10-1234567890.log"}
    other = {"brain-2026-01-10-copy.log", "brain-test-an-old.log", "brain-2026-02-30.log"}
    for name in own | other:
        (tmp_path / name).touch()
        os.utime(tmp_path / name, (1, 1))
    link = tmp_path / "brain-2026-01-11.log"
    link.symlink_to("brain-2026-01-10-copy.log")
    logs.turn_over(log, 7)
    assert {p.name for p in tmp_path.iterdir()} == other | {log.name, link.name}


@pytest.mark.parametrize("first,more,whole", [("先别。", "打开 Safari", "先别 打开 Safari"), ("不要……", "发出去", "不要…… 发出去"), ("跟他说，先不要", "改代码", "跟他说，先不要 改代码"),
                                              ("不。", "打开 Safari", "不，打开 Safari"), ("不用，", "切回 Claude", "不用，切回 Claude"), ("打开。", "备忘录", "打开，备忘录"), ("先别。", "", "先别。")])
def test_a_prohibition_goes_on_without_a_comma(first, more, whole):
    """The real model opened it every time after "先别，打开 Safari" and never after "先别 打开 Safari"."""
    assert join_speech(first, more) == whole


@pytest.mark.parametrize("first", ["这张照片我不要", "分别", "这个级别"])
def test_only_a_bare_prohibition_goes_on_without_a_comma(first):
    assert join_speech(first, "把它删了") == first + "，把它删了"
