"""Sentences are cut by pauses, and only a whole one starts anything. No microphone, no models, no input."""
import asyncio
import time
from types import SimpleNamespace as NS

import pytest

from skydive_agent.actions import guard
from skydive_agent.audio import vad as vads
from skydive_agent.audio.vad import EnergyVAD, SileroVAD, make_vad
from skydive_agent.config import VADConfig
from skydive_agent.intent import ordered
from tests.fakes import until
from tests.test_voice_id import SECOND, go, said, says, stopped, tasks, turn

NEVER = float("-inf")  # the sound since then is long enough


def everybody(words):
    t, log, heard = turn(None, words)
    t.ids = None
    return t, log, heard


def test_the_first_sounds_and_the_quiet_end_belong_to_the_sentence():
    v = SileroVAD(VADConfig(start_ms=90, hangover_ms=300, partial_min_ms=96), prob_fn=lambda buf: float(bool(buf[0])))
    on, off = b"\1" * 1024, bytes(1024)
    v.feed(off * 5 + on)
    assert v.onset_pending
    events = v.feed(on * 2)
    assert not v.onset_pending and v.in_speech and events[-1].kind == "speech_partial" and events[-1].pcm.endswith(on * 3)
    v.feed(on * 10 + off * 2)
    assert v.draft_pcm() == on * 13 + off * 2
    assert v.feed(off * 8)[-1].pcm == on * 13 + off * 10


def test_without_silero_it_goes_by_loudness(monkeypatch, capsys):
    def missing(_given=""):
        raise FileNotFoundError("no silero-vad")
    monkeypatch.setattr(vads, "_silero_file", missing)
    assert make_vad(VADConfig(backend="silero")).backend_name == "energy" and "silero" in "".join(capsys.readouterr())
    assert isinstance(make_vad(VADConfig(backend="energy")), EnergyVAD)


def test_going_on_while_the_first_half_is_being_heard_never_does_the_first_half():
    async def run():
        t, log, _ = everybody("")
        begun, release = asyncio.Event(), asyncio.Event()

        async def decode(pcm, rate, **_):
            begun.set()
            await release.wait()
            return NS(text="点击发送" if pcm == b"1" else "不对，先别发送", elapsed_ms=0, final_available=True)
        t.s.asr.transcribe_final = decode
        first = asyncio.create_task(t.finish(b"1", t.gen, 0, None, NEVER, None))
        await begun.wait()
        t.start()
        second = asyncio.create_task(t.finish(b"2", t.gen, 0, None, NEVER, None))
        release.set()
        await asyncio.gather(first, second)
        assert "点击发送" not in tasks(log) and all("先别发送" in x and not ordered(x) for x in tasks(log))
        assert any("点击发送，不对" in d.get("text", "") for e, d in log if e == "live.transcript")
    go(run)


def test_a_beginning_sound_holds_everything_back_and_a_stop_ends_it():
    async def run():
        t, log, _ = everybody("点击日历")
        t.s.vad.onset_pending = True
        job = asyncio.create_task(t.finish(b"", t.gen, 0, None, NEVER, None))
        await asyncio.sleep(.02)
        assert not job.done()
        t.forget()
        await job
        assert not tasks(log)
    go(run)


def test_a_microphone_that_has_stalled_is_not_silence():
    async def run():
        t, log, _ = everybody("按发送")
        t.packet(40)
        t.last_packet -= 1
        await t.finish(b"", t.gen, 0, None, 40, None)
        assert not tasks(log) and t.held == "" and said(log)
    go(run)


@pytest.mark.parametrize("acted", [True, False])
def test_a_hum_and_then_a_stall_stops_nothing(acted):
    async def run():
        t, log, _ = everybody("嗯")
        await says(t, "打开设置", None)
        if acted:
            t.begun()
        t.packet(40)
        t.last_packet -= 1
        t.start()
        t.gen += 1
        t.words = "嗯"
        await t.finish(b"", t.gen, 0, None, 40, None)
        assert not stopped(log) and not said(log)
    go(run)


def test_a_hum_before_a_stall_does_not_erase_an_objection():
    async def run():
        t, log, _ = everybody("发吧")
        await says(t, "发吧", None)
        t.start()
        t.words = "等一下，先不要发给他"
        t.ended(SECOND)
        await until(lambda: "先不要" in t.held)
        t.start()
        t.packet(40)
        t.last_packet -= 1
        t.words = "嗯"
        await t.finish(SECOND, t.gen, 0, None, 40, None)
        assert stopped(log) and tasks(log) == ["发吧"] and not t.held
    go(run)


def test_a_hum_cannot_make_earlier_words_an_answer():
    async def run():
        t, log, _ = everybody("执行吧")
        t.start(100)
        began = t.speaks_since
        t.open = "command:关机"
        t.ended(SECOND)
        await until(lambda: t.held)
        t.start()
        t.words = "嗯"
        await t.finish(SECOND, t.gen, 0, None, NEVER, None)
        assert tasks(log) == ["执行吧"] and t.s.runtime.said_at == began
        t.begun()
        await says(t, "可以", None)
        assert t.s.runtime.said_at > began
    go(run)


@pytest.mark.parametrize("first,more", [("先别", "重启服务器"), ("不要。", "打开 Chrome"), ("不，", "打开 Chrome"), ("别。", "点第三个"), ("先不", "可以")])
def test_a_no_stops_at_once_and_stays_with_what_follows(first, more):
    async def run():
        t, log, _ = everybody(first)
        t.s.runtime.is_idle = False
        t.open = "command:重启服务器"
        t.start()
        t.ended(SECOND)
        await asyncio.sleep(.02)
        assert stopped(log) and not tasks(log) and not t.open
        t.start()
        t.words = more
        await t.finish(SECOND, t.gen, 0, None, NEVER, None)
        whole = first.rstrip("。，") + ("，" if first[0] == "不" and first[1] != "要" else " ") + more
        assert tasks(log) == [whole]
        t.begun()
        await says(t, "打开设置", None)
        assert tasks(log) == [whole, "打开设置"]
    go(run)


def test_a_pause_and_a_hum_do_not_make_a_no_a_request():
    async def run():
        t, log, _ = everybody("先别")
        t.start()
        t.ended(SECOND)
        await until(lambda: t.held)
        t.start()
        t.words = "嗯"
        await t.finish(SECOND, t.gen, 0, None, NEVER, None)
        assert not tasks(log) and not t.held
    go(run)


@pytest.mark.parametrize("how", ["stalled", "not verified", "broken"])
def test_words_that_were_lost_may_have_been_a_no(how):
    """ "等一下，先不要发给他", and the microphone was changed in that moment: the message went out. A later "可以" paid."""
    async def run():
        t, log, _ = everybody("等一下，先不要发给他")
        await says(t, "发吧", None)
        t.begun()
        t.open = "money"
        if how == "stalled":
            t.packet(40)
            t.last_packet -= 1
            t.start()
            t.gen += 1
            await t.finish(b"", t.gen, 0, None, 40, None)
        else:
            async def decode(pcm, rate, **_):
                if how == "broken":
                    raise RuntimeError("x")
                return NS(text="等一下先别买我再看看", elapsed_ms=0, final_available=False)
            t.s.asr.transcribe_final = decode
            t.start()
            t.gen += 1
            await t._finish(b"", t.gen, 0, None, NEVER, None)
        assert stopped(log) and said(log) and t.open is None and tasks(log) == ["发吧"]
    go(run)


@pytest.mark.parametrize("phrase", ["算了", "取消", "别动", "不"])
def test_a_no_ends_what_was_about_to_be_done(phrase):
    async def run():
        t, log, _ = everybody(phrase)
        t.held = "点击发送"
        t.s.runtime.is_idle = False
        await t.finish(b"", t.gen, 0, None, NEVER, None)
        assert not tasks(log) and t.held == "" and stopped(log) == ["voice_cancelled"]
    go(run)


def test_what_only_the_quick_one_has_heard_is_not_done():
    async def run():
        t, log, _ = everybody("按一下发送")

        async def not_sure(pcm, rate, **_):
            return NS(text="按一下发送", elapsed_ms=0, final_available=False)
        t.s.asr.transcribe_final = not_sure
        t.s.runtime.is_idle = False
        await t.finish(b"", t.gen, 0, None, NEVER, None)
        # and what is going on does not simply go on: the words may have been "先别发"
        assert not tasks(log) and stopped(log) and said(log) and t.before_first == ""
    go(run)


def test_a_cough_lets_the_task_go_on():
    async def run():
        t, log, _ = everybody("打开设置")
        await says(t, "打开设置", None)
        t.begun()
        await says(t, "嗯", None)
        assert tasks(log) == ["打开设置"] and not stopped(log) and ("pause", False) in log and not t.blocked()
        log.clear()
        await says(t, "", None)
        assert log == [("pause", False)]
    go(run)


def test_words_that_come_before_anything_was_done_make_one_request():
    async def run():
        t, log, _ = everybody("")
        await says(t, "打开设置", None)
        await says(t, "里的声音", None)
        assert tasks(log) == ["打开设置", "打开设置，里的声音"]
        t.begun()
        await says(t, "再打开日历", None)
        assert tasks(log)[-1] == "再打开日历"
    go(run)


@pytest.mark.parametrize("tail", [bytes(5120), b"\xff\x1f" * 2560])
def test_the_check_made_in_the_pause_counts_only_if_it_stayed_quiet(tail):
    async def run():
        t, log, _ = everybody("点一下照片")
        calls, v = [], t.s.vad

        async def decode(pcm, rate, **_):
            calls.append(pcm)
            return NS(text="点一下照片", final_available=True, elapsed_ms=1)
        t.s.asr.transcribe_final = decode
        v.cfg = NS(hangover_ms=300, speech_dbfs=-50)
        t.s.cfg.vad.speech_dbfs = -50
        v.in_speech, v.tail_ms = True, 160
        prefix = b"\x03\x00" * 2400 + bytes(5120)
        v.draft_pcm = v.verification_pcm = lambda: prefix
        t.proposal = asyncio.create_task(asyncio.sleep(0, result=[1, 2]))
        t.tail()
        await t.check[1]
        assert calls == [prefix + bytes(5120)] and not tasks(log)
        v.in_speech = False
        t.gen += 1
        await t.finish(prefix + tail, t.gen, 0, t.proposal, NEVER, t.check)
        assert len(calls) == (2 if any(tail) else 1) and calls[-1] == prefix + tail and tasks(log) == ["点一下照片"]
    go(run)


@pytest.mark.parametrize("words,begins", [("点一下照片", True), ("然后把那个", False), ("", False)])
def test_a_plain_order_is_thought_about_before_the_good_recogniser_has_it(words, begins):
    async def run():
        t, _, _ = everybody("")
        got, v = [], t.s.vad
        t.s.runtime.get_ready = lambda said="": got.append(said)
        t.start()
        got.clear()
        t.guessed, v.in_speech, v.tail_ms = words, True, 32
        v.draft_pcm, v.verification_pcm = lambda: SECOND, lambda: b""
        t.s.asr.draft = lambda pcm: asyncio.sleep(5, ("", []))
        t.tail()
        assert got == ([words] if begins else [])
        t.forget()
    go(run)


def test_an_error_while_listening_is_told_and_blocks_nothing():
    async def run():
        t, log, _ = everybody("")

        async def broken(pcm, rate, **_):
            raise RuntimeError("no model")
        t.s.asr.transcribe_final = broken
        t.start()
        t.ended(SECOND)
        await asyncio.gather(*t.jobs, return_exceptions=True)
        await asyncio.sleep(0)
        assert ("pause", False) in log and said(log) and not t.busy_hearing and not t.blocked()
    go(run)


def test_an_error_while_something_is_done_stops_it():
    """What could not be heard may have been "先别发"."""
    async def run():
        t, log, _ = everybody("打开设置")
        await says(t, "打开设置", None)
        t.begun()

        async def broken(pcm, rate, **_):
            raise RuntimeError("no model")
        t.s.asr.transcribe_final = broken
        t.start()
        t.ended(SECOND)
        await asyncio.gather(*t.jobs, return_exceptions=True)
        assert stopped(log) == ["voice_cancelled"] and "停下" in said(log)[-1]
    go(run)


@pytest.mark.parametrize("words,left,calls_off", [("不用了", "跟他说", False), ("先别发", "输入", False), ("算了", "跟他说", True), ("不用了", "打开设置", True)])
def test_a_no_after_a_pause_may_be_what_is_to_be_written(words, left, calls_off):
    async def run():
        t, log, _ = everybody(words)
        t.held = left
        await t.finish(b"", t.gen, 0, None, NEVER, None)
        assert (tasks(log) == []) == calls_off and (calls_off or tasks(log) == [f"{left}，{words}"])
    go(run)


@pytest.mark.parametrize("like,after,paid", [(.8, 30, True), (None, 3, True), (None, 30, False), (.35, 30, False), (.1, 3, False)])
def test_a_short_noise_pays_for_nothing(like, after, paid):
    """a third of a second of something was heard as "对。"."""
    async def run():
        t, log, _ = turn(.8, "")
        await says(t, "帮我把这个买了", .8)
        t.begun()
        t.s.runtime.is_idle, t.open = True, "money"
        t.sure_at -= after
        await says(t, "对。", like, seconds=1 if like in (None, .35) else 2)
        assert (len(tasks(log)) == 2) == paid and (paid or said(log))
    go(run)


def test_two_connections_do_not_share_a_question():
    from skydive_agent.actions import scope
    question = guard.Held("send", "app", "要发送吗")

    async def one(mine):
        scope.start()
        scope.now().held = mine
        await asyncio.sleep(.01)
        return await asyncio.to_thread(guard.held)

    async def both():
        return await asyncio.gather(one(question), one(None))
    assert asyncio.run(both()) == [question, None]


def test_the_wait_for_a_sound_to_become_words_ends():
    async def run():
        t, _, _ = everybody("")
        t.committed = t.gen
        assert not t.blocked() and await t.settled()
        t.s.vad.in_speech = True
        job = asyncio.create_task(t.settled())
        await asyncio.sleep(.03)
        assert t.blocked() and not job.done()
        t.s.vad.in_speech = False
        assert await job
        began = time.monotonic()
        t.gen += 1  # words that never came to anything
        assert not await t.settled() and time.monotonic() - began < 2
    go(run)


def test_a_quick_no_does_not_disqualify_the_words_verified_after_it():
    async def run():
        t, log, _ = everybody("不。")

        async def decode(*a, **kw):
            return NS(text=t.words, elapsed_ms=0, final_available=t.words != "不。")
        t.s.asr.transcribe_final = decode
        t.s.runtime.is_idle = False
        t.start()
        t.ended(SECOND)
        await until(lambda: stopped(log))
        t.start()
        t.words = "打开 Chrome"
        await t.finish(SECOND, t.gen, 0, None, NEVER, None)
        assert tasks(log) == ["不，打开 Chrome"] and not said(log)
    go(run)


@pytest.mark.parametrize("like,idle,kept", [(None, True, False), (.9, True, True), (None, False, True)])
def test_a_noise_alone_does_not_negate_the_next_request(like, idle, kept):
    async def run():
        t, log, _ = turn(like, "别。", idle=idle)
        t.start()
        t.ended(SECOND)
        await until(lambda: not t.busy_hearing or t.held)
        await says(t, "打开 Chrome", .9)
        assert tasks(log) == [("别 " if kept else "") + "打开 Chrome"]
        assert idle or stopped(log)
    go(run)


def test_a_stall_is_no_end_to_a_prohibition():
    async def run():
        t, log, _ = everybody("先别")
        t.packet(40)
        t.start()
        t.last_packet -= 1
        pause = asyncio.create_task(t.finish(SECOND, t.gen, 0, None, t.audio_ms, None))
        await asyncio.sleep(.1)
        assert not pause.done()
        t.start()
        await pause
        t.words = "重启服务器"
        await t.finish(SECOND, t.gen, 0, None, NEVER, None)
        assert tasks(log) == ["先别 重启服务器"]
    go(run)


def test_a_short_no_to_what_was_written_but_not_sent_counts(monkeypatch):
    """"写好了，还没发。" … "别" … "发": the no, too short to know the voice by, was dropped as a bump, and the 发 went through."""
    async def run():
        t, log, _ = turn(None, "别。", idle=True)
        t.s.runtime.free.offers_to_send = lambda: True
        t.start()
        t.ended(SECOND)
        await until(lambda: t.held)
        t.start()
        t.words = "发"
        await t.finish(SECOND, t.gen, 0, None, NEVER, None)
        assert tasks(log) in ([], ["别 发"])
    go(run)
