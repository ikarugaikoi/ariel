"""Only the user's voice counts. No microphone, no models: the likeness is given."""
import asyncio
import math
import random
import time
from types import SimpleNamespace as NS

import numpy as np
import pytest

from skydive_agent.actions import guard
from skydive_agent.api import voice_turn
from skydive_agent.api.voice_turn import VoiceTurn
from skydive_agent.audio import voice_id
from skydive_agent.audio.vad import SileroVAD
from skydive_agent.config import VADConfig
from skydive_agent.endpoint import strip_onset
from skydive_agent.intent import answer, ordered
from skydive_agent.local_words import called, maybe_called, strip_name

SECOND = b"\1\0" * 16000


@pytest.fixture(autouse=True)
def _short_pauses(monkeypatch):
    """The pause before acting is tested elsewhere; here it only has to exist."""
    real = voice_turn.wait_ms
    monkeypatch.setattr(voice_turn, "wait_ms", lambda *a, **k: real(*a, **k) / 20)


KALDI_SHAPE = (98, 80)
KALDI = [[1.218, -0.23, 0.107, -0.262, -0.019], [1.209, 0.67, 0.218, -0.182, -0.175], [1.296, 1.212, 0.187, -0.035, -0.793], [1.384, 0.884, 0.146, -0.118, -0.39]]


@pytest.mark.parametrize("like, ms, expect", [
    (.8, 2000, True), (.1, 2000, False), (.49, 1000, False),
    (.6, 500, True),    # short, but clearly the user
    (.1, 500, False),   # short, and clearly not
    (.35, 500, None),   # short and unclear
    (None, 200, None),
])
def test_verdict(like, ms, expect):
    assert voice_id.verdict(like, ms, .5) is expect


def test_the_quiet_end_is_cut_where_the_detector_put_it():
    cfg = VADConfig(start_ms=90, hangover_ms=300, partial_min_ms=96)
    v = SileroVAD(cfg, prob_fn=lambda buf: float(bool(buf[0])))
    end = v.feed(b"\1" * 1024 * 12 + bytes(1024) * 12)[-1]
    assert end.kind == "speech_end" and voice_id.spoken(end.pcm, cfg.hangover_ms) == b"\1" * 1024 * 12  # 384 ms, not 404


@pytest.mark.parametrize("text, yes", [
    ("Ariel，打开设置", True), ("嗯，艾瑞尔，停", True), ("Hey Ariel, open Safari", True),
    ("搜索 Ariel", False), ("Ariel 的歌很好听", False), ("打开设置", False), ("", False),
])
def test_called(text, yes):
    assert called(text) is yes


@pytest.mark.parametrize("text, yes", [
    ("Aiel？往下滚", True), ("艾瑞，打开设置", True), ("哎，阿里尔，停", True), ("Area, 往下", True), ("ありえる、開いて", True), ("ありがとう", False),
    ("大家好，欢迎", False), ("爱的人", False), ("哎呀真好", False), ("And then we", False), ("", False),
])
def test_maybe_called(text, yes):
    assert maybe_called(text) is yes


def turn(like, words, *, idle=True, quick_words=None):
    """A VoiceTurn whose speaker sounds `like` this much like the user and says `words`."""
    log, heard = [], []

    async def emit(event, **d):
        log.append((event, d))

    async def quick(pcm, rate):
        heard.append("quick")
        return NS(text=quick_words or t.words, elapsed_ms=0, final_available=True)

    async def final(pcm, rate, **_):
        heard.append("final")
        await asyncio.sleep(t.slow)
        return NS(text=t.words, elapsed_ms=0, final_available=True)

    async def start(text, source):
        log.append(("task", text))
        r.is_idle = False

    async def stop(reason):
        log.append(("stopped", reason))
        r.is_idle = True

    async def nothing(*a, **k):
        pass

    def drop():
        t.open = None
    free = NS(open_question=lambda: t.open, drop=drop, not_ready=lambda: None, asked=None, offers_to_send=lambda: False)
    r = NS(is_idle=idle, free=free, call_off=lambda: free.drop(), get_ready=lambda said="": None, voice_known=True, stop_current=stop, set_soft_pause=lambda on: log.append(("pause", on)))
    s = NS(runtime=r, vad=NS(in_speech=False, onset_pending=False, backend_name="silero", reset=lambda: None), asr=NS(transcribe=quick, transcribe_final=final),
           cfg=NS(vad=NS(hangover_ms=300, speech_dbfs=-45)), emit=emit, start_task=start, at_rest=nothing)
    t = VoiceTurn(s)
    t.words, t.slow, t.open, t.gen = words, 0, None, 1
    t.ids = NS(likeness=lambda pcm: like, threshold=.5)
    return t, log, heard


async def says(t, words, like, seconds=2, early=False):
    """One whole utterance, the way the session feeds it: both ends count up the generation."""
    t.words = words
    if t.ids:
        t.ids.likeness = lambda pcm: like
    t.s.vad.in_speech = True
    t.start()
    if early and t.ids:
        t._listen(SECOND, 1100)
        if t.asking:
            await t.asking
    t.s.vad.in_speech = False
    t.gen += 1
    await t.finish(SECOND * seconds, t.gen, time.monotonic(), None, float("-inf"), None)


def tasks(log):
    return [d for e, d in log if e == "task"]


def stopped(log):
    return [d for e, d in log if e == "stopped"]


def said(log):
    return [d["text"] for e, d in log if e == "say"]


def go(coro):
    asyncio.run(coro())


def rest(t, seconds=60):
    """Time passes, and what ran is done."""
    t.s.runtime.is_idle, t.before_first, t.held = True, "", ""
    t.sure_at -= seconds
    t.others_at -= seconds
    t.missed_at -= seconds


def test_a_video_is_not_heard_and_the_user_is():
    async def run():
        t, log, heard = turn(.1, "")
        for words in ("天呐，大家分享了比较轻松的话题", "今天的新闻", "打开设置", "点击发送"):
            await says(t, words, .1, early=True)
        assert not tasks(log) and not [d for e, d in log if e == "live.transcript"] and set(heard) == {"quick"}
        await says(t, "往下滚", .8)
        assert tasks(log) == ["往下滚"]
    go(run)


def test_the_first_words_of_a_video_go_with_the_rest_of_its_sentence():
    async def run():
        t, log, _ = turn(.35, "")
        await says(t, "大家好", .35, seconds=1)
        assert tasks(log) == ["大家好"]  # too short to tell, nobody else lately: benefit of the doubt
        await says(t, "欢迎来到今天的节目", .1, early=True)
        assert tasks(log) == ["大家好"] and stopped(log) == ["not_the_user"] and not t.held
        await says(t, "谢谢", .35, seconds=1)
        assert tasks(log) == ["大家好"]  # the video is on: unclear words are not enough now
        rest(t)
        await says(t, "往下", .35, seconds=1)
        assert tasks(log)[-1] == "往下"
    go(run)


def test_the_name_wakes_ariel_in_any_voice_for_harmless_things_only():
    async def run():
        t, log, heard = turn(.1, "", quick_words="Aiel？往下滚")
        await says(t, "Ariel，往下滚", .1, early=True)
        assert tasks(log) == ["Ariel，往下滚"] and heard == ["quick", "final"]
        for words in ("Ariel，删除", "Ariel，Ariel，点击发送", "Ariel，帮我写一句你好", "Ariel，继续"):
            t, log, _ = turn(.1, "")
            await says(t, words, .1)
            assert not tasks(log) and said(log), words
    go(run)


def test_the_name_alone_answers_no_question():
    async def run():
        for words in ("Ariel，可以", "Ariel，Ariel，发送", "Ariel，往下滚"):
            t, log, _ = turn(.1, "")
            t.open = "send"
            await says(t, words, .1)
            assert not tasks(log) and said(log)
    go(run)


def test_the_user_taken_for_somebody_else_at_first_is_still_heard_properly():
    async def run():
        t, log, heard = turn(.8, "", quick_words="输入然后发送")
        t.s.vad.in_speech = True
        t.start()
        t.mine = False
        t.words, t.s.vad.in_speech = "输入不要发送", False
        t.gen += 1
        await t.finish(SECOND * 2, t.gen, time.monotonic(), None, float("-inf"), None)
        assert tasks(log) == ["输入不要发送"] and heard == ["final"]
    go(run)


WORDS = ["点击发送", "发送", "删除", "可以", "好的", "先不", "不对", "别", "等", "等一下", "取消", "停", "嗯", "", "那个", "输入", "回复", "继续", "明天再发",
         "别发出去", "不要删除", "打开微信", "往下滚", "我马上就到", "今天的新闻", "Ariel，发送", "Ariel，不要删除"]


def not_for_strangers(words, like, kind):
    """The one exception to "everybody counts": a clearly different voice agrees to nothing and orders nothing grave."""
    bare = strip_onset(strip_name(words))
    return like == .1 and bool(kind and answer(kind, bare) is True or ordered(bare) or guard.orders(bare))


@pytest.mark.parametrize("seed", range(60))
@pytest.mark.parametrize("kind", [None, "send", "delete"])
def test_in_the_middle_of_something_nothing_has_changed(monkeypatch, seed, kind):
    """The promise that makes the voice check safe: once the user has begun, every word of anybody has the very same effect
    as without it, except that a voice that is clearly another one cannot agree to sending or order it. Random conversations, compared step by step."""
    monkeypatch.setattr(voice_turn, "wait_ms", lambda *a, **k: 0)
    rnd = random.Random(f"{seed} {kind}")
    script = [(rnd.choice(WORDS), rnd.choice([.8, .35, .1]), rnd.random() < .5, rnd.random() < .3, rnd.random() < .3) for _ in range(12)]

    async def run(ids):
        t, log, _ = turn(.8, "")
        t.open, voices = kind, t.ids
        await says(t, "打开设置", .8)  # the user, for certain
        for words, like, early, lands, done in script:
            if lands:
                t.begun()
            if done:
                t.s.runtime.is_idle = True
            t.ids = voices if ids else None
            if not ids and not_for_strangers(words, like, t.open):
                log.append(("say", {"text": "这一声不像是你说的，没算数。要的话你再说一次，或者点「可以」。", "ask": False}))
                words = ""
            await says(t, words, like, seconds=1 if ids and like == .35 else 2, early=early)
        return [x for x in log if x[0] in ("task", "stopped", "say")], t.open
    assert asyncio.run(run(True)) == asyncio.run(run(False)), script


@pytest.mark.parametrize("seed", range(120))
def test_nothing_grave_happens_that_did_not_happen_before(monkeypatch, seed):
    """Ariel was idle, so words are being dropped. Whatever is dropped, an order to send or a yes takes effect only where
    it would have taken effect with every word heard."""
    monkeypatch.setattr(voice_turn, "wait_ms", lambda *a, **k: 0)
    rnd = random.Random(seed)
    kind = rnd.choice([None, "send", "delete"])
    script = [(rnd.choice(WORDS), rnd.choice([.8, .35, .1])) for _ in range(6)]

    async def run(ids):
        t, log, _ = turn(.8, "")
        t.others_at = time.monotonic() - rnd.choice([1, 100])
        t.open, voices, out = kind, t.ids, []
        for i, (words, like) in enumerate(script):
            before = len(tasks(log))
            t.ids = voices if ids else None
            await says(t, words if ids or not not_for_strangers(words, like, t.open) else "", like, seconds=1 if ids and like == .35 else 2)
            for x in tasks(log)[before:]:
                bare = strip_onset(strip_onset(x))
                if ordered(bare) or (t.open and answer(t.open, bare) is True):
                    out.append(i)
                t.open = None  # the runtime takes the question with the next request, whatever it is
        return out
    new, old = asyncio.run(run(True)), asyncio.run(run(False))
    assert set(new) <= set(old), (kind, script, new, old)


def test_a_breath_in_which_words_were_missed_ends_when_it_ends():
    async def run():
        t, log, _ = turn(.8, "")
        t.others_at = time.monotonic() - 20
        for words in ("输入", "嗯", "", "呃"):  # two seconds between any two
            t.missed_at -= 2
            await says(t, words, .35, seconds=1)
        t.missed_at -= 2
        await says(t, "发送", .8)
        assert not tasks(log) and said(log)
        t.missed_at -= 2
        await says(t, "发送", .8)  # said again, it is meant
        assert tasks(log) == ["发送"]
        t, log, _ = turn(.8, "")
        await says(t, "今天的新闻", .1)
        await says(t, "打开微信", .8)
        t.begun()
        await says(t, "点击发送", .8)  # the request before it came through whole
        assert tasks(log) == ["打开微信", "点击发送"]
    go(run)


def test_a_no_after_a_video_is_not_met_with_say_it_again():
    async def run():
        t, log, _ = turn(.8, "")
        await says(t, "今天的新闻", .1)
        await says(t, "把这条消息删掉", .8)
        t.begun()
        t.open = "delete"
        await says(t, "先不要继续", .8)
        assert tasks(log)[-1] == "先不要继续"  # the runtime takes the question with it
    go(run)


def test_with_somebody_else_speaking_an_open_question_is_gone():
    async def run():
        t, log, _ = turn(.8, "")
        t.open = "send"
        await says(t, "今天的新闻", .1)
        assert t.open is None and said(log)
    go(run)


@pytest.mark.parametrize("words, yes", [("继续", True), ("接着做", True), ("先不要继续", False), ("不用继续了", False), ("先别继续", False),
    ("先别停", True), ("先别停，继续", True), ("不要停，继续", True), ("别再继续", False), ("别停", True), ("不要再继续了", False)])
def test_resumes(words, yes):
    from skydive_agent.intent import resumes
    assert resumes(words) is yes


def test_a_request_never_answers_its_own_question_and_is_not_done_twice(monkeypatch):
    async def run():
        for sound, like in (("嗯", .8), ("", .8)):
            t, log, _ = turn(.8, "")
            await says(t, "删除", .8)
            t.begun()  # the question comes up
            await says(t, sound, like)
            assert tasks(log) == ["删除"]
            real = t.start
            t.start = lambda: (real(), t.begun())  # it lands in a thread while somebody makes a sound
            await says(t, "音量调大一点", .8)
            await says(t, sound, like)
            assert tasks(log) == ["删除", "音量调大一点"]
            t.start = real
            await says(t, "音量调大一点吧", .8)
            assert tasks(log)[-1] == "音量调大一点吧"
    go(run)


def test_a_typed_task_is_not_disturbed_by_a_video():
    async def run():
        t, log, _ = turn(.1, "")
        t.reset()  # as _start_task does for typed text
        t.s.runtime.is_idle = False
        await says(t, "今天的新闻", .1)
        assert not stopped(log) and not tasks(log) and not t.blocked()
    go(run)


def test_ariel_listens_strictly_again_after_a_while():
    async def run():
        t, log, _ = turn(.8, "")
        await says(t, "打开设置", .8)
        await says(t, "今天的新闻", .1)
        assert tasks(log)[-1].endswith("今天的新闻")  # still part of the conversation, as before
        rest(t, voice_turn.ENGAGED_S + 1)
        t.others_at = float("-inf")
        n = len(tasks(log))
        for words in ("天气预报", "接下来", "点击发送"):  # even though the last task came from the video itself
            await says(t, words, .1)
        assert len(tasks(log)) == n
    go(run)


@pytest.mark.parametrize("second, like", [("今天的新闻", .1), ("嗯", .8)])
def test_half_a_sentence_never_stays_on_the_screen(second, like):
    async def run():
        t, log, _ = turn(.8, "")
        t.start()
        await t.caption("天呐")
        await says(t, second, like)  # begins before anybody took the first words away
        assert [d["text"] for e, d in log if e == "live.transcript"][-1] == "" and not t.shown
    asyncio.run(run())


def test_features_are_kaldis():
    """Values from torchaudio.compliance.kaldi.fbank for the same sound."""
    x = np.array([.2 * math.sin(2 * math.pi * 180 * i / 16000) + .05 * math.sin(2 * math.pi * 3000 * i / 16000 + (i // 4000)) for i in range(16000)], np.float32)
    f = voice_id.features(x)
    assert f.shape == KALDI_SHAPE and np.allclose(f[::25, ::16], KALDI, atol=.01)


def test_whose_words_they_are_known_to_be():
    """What is too short to tell counts as the user's in the middle of a talk with them, and at no other time."""
    async def run():
        t, log, _ = turn(.8, "打开浏览器")
        await says(t, "打开浏览器", .8)
        assert t.s.runtime.voice_known
        t.s.runtime.is_idle = True
        await says(t, "可以", None, seconds=1)  # right after it
        assert t.s.runtime.voice_known
        rest(t)
        await says(t, "对。", None, seconds=1)  # an hour later, out of nothing
        assert tasks(log)[-1] == "对。" and not t.s.runtime.voice_known
        await says(t, "不可。", None, seconds=1)  # Ariel is busy with the first noise: that makes the second no better
        assert tasks(log)[-1].endswith("不可。") and not t.s.runtime.voice_known
        rest(t)
        await says(t, "帮我看看天气", .8)
        t.sure_at -= 60  # it takes a minute, and is still being done
        await says(t, "对。", None, seconds=1)
        assert t.s.runtime.voice_known
        await says(t, "对。", .1)  # clearly another voice, while something is being done
        assert not t.s.runtime.voice_known
        rest(t)
        await says(t, "Ariel，看一下天气", None, seconds=1)
        assert t.s.runtime.voice_known
        t.ids = None  # no voice was learned: everybody is the user
        rest(t)
        await says(t, "对。", None, seconds=1)
        assert t.s.runtime.voice_known
    go(run)
