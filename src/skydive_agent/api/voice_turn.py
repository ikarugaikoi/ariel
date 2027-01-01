"""From sound to a request: whose voice it is, what was said, and whether more is coming.

Sentences are cut by pauses. What was heard is held until the pause has lasted long enough for what it says, and joined with what
comes after it. Only a complete sentence starts anything; what is thought about before that is thrown away if it goes on
differently.
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import TYPE_CHECKING, Any

from ..actions import guard
from ..audio import voice_id
from ..audio.final_asr import choose
from ..audio.vad import rms_dbfs
from ..endpoint import NEGATIVE_PREFIX, incomplete, normalized, strip_onset, wait_ms
from ..intent import answer, delicate, ordered, resumes
from ..local_words import called, is_no, join_speech, maybe_called, strip_name

if TYPE_CHECKING:
    from .session import AppSession

ENGAGED_S = 6.0  # this long after the user spoke, everything is taken as part of the conversation
GAP_S = 0.45     # so long without sound from the microphone is no silence: it has stalled
_FOR_WORDS = re.compile(r"(?:输入|打上|写上|键入|填上?|说|回复?|写)[\s,，:：。.]*$")  # what comes next is to be written
_HALT = re.compile(r"(?:停|停下|停止|别动|打住|stop)[。！! .]*", re.I)  # anybody may stop it
_CANCEL = re.compile(r"(?:停|停下|停止|别动|打住|算了|取消|stop|cancel)[。！! .]*", re.I)
_ONSET = re.compile(r"[嗯啊呃哦把给请帮我在你先将这那开点往按打查搜向切写输新选滚再看回用读关到让调上下去发划拉滑说来][。.!！]?")  # shown while more is coming, but a noise on its own

_FILLERS = {
    "嗯", "啊", "呃", "哦", "唉", "喂",
    "うん", "ん", "あ", "あー", "ああ", "えー", "ええ", "えっと", "えーと", "うーん", "あの", "はい",
    "음", "어", "아", "응", "흠", "그", "네", "예",
    "uh", "um", "hm", "hmm", "ah", "oh", "okay", "ok", "yeah", "yep", "yes", "no", "can", "too", "p", "a", "i",
}
# A single kana is a common misreading of noise, so kana needs two in a row.
_READABLE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff\uac00-\ud7a3]|[\u3041-\u30ff]{2}")


def filler(text: str) -> bool:
    """A hum, a breath, or what background music is heard as."""
    said = text.strip().strip("。，！？,.!?…~～、 ")
    return (not said or said.lower() in _FILLERS or bool(re.fullmatch(r"[A-Za-z]", said))  # a breath heard as "u." once ended a sentence for the user
            or bool(re.fullmatch(r"[\u4e00-\u9fff]", said)) and said not in "停行好对不发删"  # noise often comes out as one character
            or len(said) <= 18 and not _READABLE.search(said))


def _quietly(task: asyncio.Task) -> None:
    if not task.cancelled() and (exc := task.exception()):
        print(f"[voice] {type(exc).__name__}: {str(exc)[:160]}", flush=True)


class VoiceTurn:
    def __init__(self, session: "AppSession"):
        self.s = session
        self.lock = asyncio.Lock()
        self.jobs: set[asyncio.Task] = set()
        self.gen = 0                      # goes up when somebody begins to speak and when they pause
        self.held = ""                    # words before a pause, waiting for the rest
        self.held_since = 0.0             # the first of these words, even across a cough
        self.decoding = 0                 # sentences that are being listened to again
        self.guess: asyncio.Task | None = None     # the quick recogniser at work on the sentence so far
        self.guessed = ""                 # its last word
        self.proposal: asyncio.Task | None = None  # the good recogniser's draft, made in the pause
        self.proposed_len = 0
        self.check: tuple[bytes, asyncio.Task] | None = None  # and that draft checked against all the sound up to now
        self.committed: int | None = None  # the sentence that was acted on
        self.unverified = False            # a part of the waiting words was only heard by the quick one
        self.before_first = ""             # the request, until something was done for it
        # the sound itself, not the clock: a stalled microphone is not silence
        self.audio_ms = self.last_packet = self.max_gap = 0.0
        self.shown = False                # words of this sentence are on the screen, not final yet
        self.started = False              # a task was already started with the waiting words …
        self.began = ""                   # … or rather with this part of them,
        self.spent = False                # and it was acted on, or asked about
        # Whose voice it is only matters while Ariel has nothing to do, see engaged().
        self.ids: Any = None              # knows the user's voice; None = everybody counts
        self.mine: bool | None = None     # is the user speaking now? None = not known yet
        self.asking: asyncio.Task | None = None
        self.sure_at = float("-inf")      # when the user last spoke for certain
        self.others_at = float("-inf")    # when somebody else last did
        self.missed_at = float("-inf")    # when words were last dropped
        self.owner = False                # what waits, runs or was asked comes from the user
        self.by_name = False              # the waiting words are not in the user's voice, only the name was said
        self.known = True                 # these words come from the user: the voice, or a talk they are in the middle of
        self.busy = True                  # engaged when this sentence began
        self.speaks_since = self.committed_at = 0.0

    # ---------------------------------------------------------------- state
    @property
    def busy_hearing(self) -> bool:
        return self.decoding > 0

    def question(self) -> str | None:
        return self.s.runtime.free.open_question()

    def engaged(self) -> bool:
        """In the middle of something with the user. Then every word counts, whoever says it, exactly as before there was
        a voice to tell apart: a "不对" must never get lost between "发送" and the sending."""
        return self.ids is None or time.monotonic() - self.sure_at < ENGAGED_S or (
            self.owner and bool(self.held or self.question() or not self.s.runtime.is_idle))

    def others_lately(self) -> bool:
        return time.monotonic() - self.others_at < voice_id.OTHERS_S

    def hushed(self) -> bool:
        """Nothing on the screen and no work for the model until it is known to be the user."""
        return not self.busy and (self.mine is False or (self.mine is None and self.others_lately()))

    def blocked(self) -> bool:
        """Somebody has begun to speak since the sentence that is being acted on: nothing goes out until it is known what they say."""
        vad = self.s.vad
        return self.committed is not None and (self.committed != self.gen or vad.in_speech or getattr(vad, "onset_pending", False))

    async def settled(self) -> bool:
        """After a sound: True once it turned out to be nothing. Real words start a new task, which ends the one waiting here."""
        end = time.monotonic() + 1.5
        while self.blocked():
            if self.s.vad.in_speech or self.decoding:
                end = time.monotonic() + 1.5
            elif time.monotonic() > end:
                return False
            await asyncio.sleep(0.01)
        return True

    def begun(self) -> None:
        """Something was done or asked. Said again, "删除" would answer its own question and "音量调大" would do it twice."""
        self.before_first, self.spent = "", True
        if self.missed_at < self.committed_at:  # the request came through whole, what follows it is something else
            self.missed_at = float("-inf")

    def left(self, words: str) -> str:
        """The waiting words without what was done or asked already, whenever that happened (even in a thread, just now)."""
        if not (words and self.started and self.spent):
            return words
        self.started = False
        return words.removeprefix(self.began.rstrip("。.，,、！! ")).lstrip("。.，,、！! ")

    def _job(self, coro: Any) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        task.add_done_callback(_quietly)
        return task

    def reset(self) -> None:
        # A question to the good recogniser that is on its way must be read to its end, even when nobody wants the answer.
        self.proposal = self.check = None
        self.before_first, self.proposed_len, self.committed = "", 0, None
        self.unverified = self.owner = False

    def forget(self) -> None:
        """What was said up to now is dropped, also what is still being listened to."""
        self.reset()
        self.held = ""
        self.gen += 1
        self.s.vad.reset()
        for task in self.jobs:
            task.cancel()
        self.guess = None

    def drop(self) -> bool:
        """Words go unheard. Before, any words at all ended an open question and took the force out of a waiting order."""
        asked, self.missed_at, self.held = bool(self.question()), time.monotonic(), ""
        self.s.runtime.free.drop()
        return asked

    async def caption(self, text: str, final: bool = False) -> None:
        self.shown = bool(text) and not final
        await self.s.emit("live.transcript", role="user", text=text, final=final)

    # ---------------------------------------------------------------- whose voice
    def _listen(self, pcm: bytes, ms: float) -> None:
        """While somebody speaks to an idle Ariel: find out who, as soon as there is enough to tell."""
        if self.busy or self.asking or ms < voice_id.SURE_MS:
            return
        gen = self.gen

        async def ask() -> None:
            like = await asyncio.to_thread(self.ids.likeness, pcm)
            if gen != self.gen:
                return
            self.mine = voice_id.verdict(like, ms, self.ids.threshold)
            if self.mine:
                self.s.runtime.get_ready("")
            if self.mine is False and self.shown:
                await self.caption("", True)
        self.asking = self._job(ask())

    async def _judge(self, pcm: bytes) -> tuple[bool | None, bool]:
        """Whose sentence was it? (the user's, or None = too short to tell; clearly somebody else's, however short)"""
        ms = len(pcm) / 32
        try:
            like = await asyncio.to_thread(self.ids.likeness, pcm)
        except Exception as exc:  # as if there had been too little to tell: Ariel must not go deaf
            print(f"[voice id] failed: {type(exc).__name__}", flush=True)
            return None, False
        mine = voice_id.verdict(like, ms, self.ids.threshold)
        print(f"[voice id] like={'-' if like is None else format(like, '.2f')} ms={ms:.0f} mine={mine}", flush=True)
        return mine, like is not None and like < self.ids.threshold / 2

    async def _admit(self, mine: bool | None, heard: str, busy: bool) -> bool:
        """Is this sentence for Ariel? With nothing going on: the user's voice, and anybody who calls it by name."""
        s, r = self.s, self.s.runtime
        waits, named = bool(self.held), called(heard)
        likely = mine or (mine is None and not self.others_lately())
        if mine is False:
            self.others_at = time.monotonic()
        if busy or likely or named or (_HALT.fullmatch(strip_onset(heard)) and (waits or not r.is_idle)):
            self.by_name = not (busy or likely) or (waits and self.by_name)
            self.owner = bool(mine or (mine is None and (busy or self.owner)))
            # A noise of a third of a second is too short to tell, and came through as "对。". It may ask or look, but not send, see
            # guard.sends_unasked. What it began does not make the next noise the user's either.
            near = min(self.speaks_since or time.monotonic(), time.monotonic()) - self.sure_at < ENGAGED_S
            self.known = bool(mine or mine is None and (named or near or busy and self.known))
            if mine:
                self.sure_at = time.monotonic()
            return True
        # Somebody else. What waits or runs is not known to be the user's either ("大家好 … 欢迎来到今天的节目"), or this
        # would be a conversation: all of it goes, so nothing can be agreed to or sent later that was taken back here.
        if self.drop():
            await s.emit("say", text="刚才有别的声音，那个问题先不算了。要做的话再说一遍。")
        if self.committed is not None and not r.is_idle:
            self.committed = None
            await r.stop_current(reason="not_the_user")
        return False

    # ---------------------------------------------------------------- while it is being said
    def packet(self, ms: float) -> None:
        now = time.monotonic()
        if self.last_packet:
            self.max_gap = max(self.max_gap, (now - self.last_packet) * 1000 - ms)
        self.last_packet = now
        self.audio_ms += ms

    def start(self, ms: float = 0.0) -> None:
        """Somebody began to speak, `ms` ago: a sound has to last a moment before it counts as speech."""
        self.gen += 1
        self.guessed = ""
        if self.guess is not None:
            self.guess.cancel()
        # Take up the request that was not acted on yet. Once a step has landed, the new request sees what was done and cannot
        # quietly repeat it.
        self.started = bool(self.before_first or (self.started and self.held))
        if self.before_first:
            self.held = self.before_first
        old, uncertain, owner = self.committed, self.unverified, self.owner
        self.reset()
        self.committed, self.owner = old, owner
        self.unverified = bool(self.held) and uncertain
        self.max_gap = 0.0
        self.mine, self.asking, self.busy, self.speaks_since = None, None, self.engaged(), time.monotonic() - ms / 1000
        if not self.hushed():
            self.s.runtime.get_ready("")

    def partial(self, pcm: bytes, ms: float, last: bool) -> None:
        """The sentence so far. `last`: the longest piece of it that has come."""
        self._listen(pcm, ms)
        if self.mine is False or not last or self.guess is not None and not self.guess.done():
            return
        gen = self.gen

        async def look() -> None:
            text = (await self.s.asr.transcribe(pcm, 16000)).text.strip()
            if gen != self.gen or not self.s.vad.in_speech:
                return
            if len(pcm) < 32 * 440 and not re.search(r"[\u4e00-\u9fff]", text):
                return  # very short sound is often taken for another language
            if not text or filler(text) and not _ONSET.fullmatch(text) or text == self.guessed:
                return
            self.guessed = text
            if not self.hushed():
                await self.caption(join_speech(self.held, text))
        self.guess = self._job(look())

    def tail(self) -> None:
        """In a pause, before it is known whether the sentence is over: the good recogniser begins with what there is."""
        s, v = self.s, self.s.vad
        if self.hushed() or not v.in_speech or not hasattr(v, "draft_pcm"):
            return
        if not v.tail_ms:
            self.proposal = self.check = None
            return
        if self.proposal is not None:
            if self.check is None and (candidate := v.verification_pcm()):
                self.check = candidate, self._job(self._verify(self.proposal, candidate, int(v.tail_ms), self.gen))
            return
        if not (pcm := v.draft_pcm()) or len(pcm) - self.proposed_len < 9600:
            return
        self.proposed_len = len(pcm)
        gen = self.gen
        if (quick := join_speech(self.held, self.guessed)) and wait_ms(quick) <= 320:
            s.runtime.get_ready(quick)  # a plain order is mostly right already, and the good recogniser takes another 0.15 s

        async def propose() -> list[int]:
            text, tokens = await s.asr.draft(pcm)
            if (text and gen == self.gen and v.in_speech and v.tail_ms and self.proposal is asyncio.current_task()
                    and len(re.sub(r"\W", "", self.guessed)) >= 2 and not self.hushed()):
                words = join_speech(self.held, choose(self.guessed, text))
                await self.caption(words)
                if gen == self.gen and v.tail_ms:
                    s.runtime.get_ready(words)
            return tokens
        self.proposal = self._job(propose())

    async def _verify(self, proposal: asyncio.Task, candidate: bytes, silence: int, gen: int) -> Any:
        """The draft against all the sound up to now, as if the sentence ended here."""
        s, v = self.s, self.s.vad
        tokens = await asyncio.shield(proposal)
        if not tokens or self.check is None or self.check[1] is not asyncio.current_task():
            return None
        if gen != self.gen and gen + 1 != self.gen or gen == self.gen and not v.tail_ms:
            return None
        # Keep the same end padding and feature-window alignment as a complete segment. A shorter spectrogram can change the words
        # at the *start*. The tail must still be heard and pass the quiet check in `_heard` before this is used.
        end_ms = ((v.cfg.hangover_ms + 31) // 32) * 32
        return await s.asr.transcribe_final(candidate + bytes((end_ms - silence) * 32), 16000, draft=tokens)

    # ---------------------------------------------------------------- when there is a pause
    def ended(self, pcm: bytes) -> None:
        self.gen += 1
        if self.guess is not None:
            self.guess.cancel()
        self.decoding += 1

        def done(task: asyncio.Task) -> None:
            self.decoding -= 1
        self._job(self._finish(pcm, self.gen, time.monotonic(), self.proposal, self.audio_ms, self.check, self.speaks_since)).add_done_callback(done)

    async def _finish(self, *what: Any) -> None:
        try:
            await self.finish(*what)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[ASR ERROR] {type(exc).__name__}: {exc}", flush=True)
            self.held = ""
            await self._not_done(False, "语音识别出了问题，这句没听到。", lost=True)  # it may have been "先别发"

    async def _nothing(self, gen: int) -> None:
        """A cough, a bump or somebody else: the task it seemed to interrupt goes on."""
        if self.shown:
            await self.caption("", True)
        if self.committed is not None:
            self.committed = gen
        self.s.runtime.free.not_ready()
        await self._go_on()

    async def _go_on(self) -> None:
        self.s.runtime.set_soft_pause(False)
        await self.s.at_rest()

    async def _decode(self, pcm: bytes, proposal: asyncio.Task | None, check: tuple[bytes, asyncio.Task] | None, other: bool) -> Any:
        """What the good recogniser makes of the whole sentence. `other`: it is somebody else's, the quick one is enough to notice the name."""
        asr, tokens = self.s.asr, None
        if other:
            ev = await asr.transcribe(pcm, 16000)
            return await asr.transcribe_final(pcm, 16000) if maybe_called(ev.text.strip()) else ev
        if proposal and not proposal.cancelled():
            # Same serial worker. A late draft cannot be overtaken; use it rather than queueing a second full decoding.
            try:
                tokens = await asyncio.shield(proposal)
            except Exception:
                pass
        if check:
            candidate, job = check
            tail = pcm[len(candidate):]
            # An internal pause may precede more speech, even in the same 40 ms packet. Reuse only for exactly this sound
            # followed by nothing but low-energy windows.
            if pcm.startswith(candidate) and len(tail) <= 160 * 32 and all(rms_dbfs(tail[i:i + 1024]) < min(-45, self.s.cfg.vad.speech_dbfs) for i in range(0, len(tail), 1024)):
                try:
                    ev = await asyncio.shield(job)
                except Exception:
                    ev = None
                if ev is not None and ev.final_available:
                    print("[turn] overlapped verification", flush=True)
                    return ev
        return await asr.transcribe_final(pcm, 16000, **({"draft": tokens} if tokens else {}))

    async def _heard(self, pcm: bytes, ended: float, proposal: asyncio.Task | None, check: tuple[bytes, asyncio.Task] | None, early: bool | None, busy: bool, since: float) -> tuple[str, Any]:
        """(what was said, if it is for Ariel; how it was heard)"""
        s, r = self.s, self.s.runtime
        judged = self._job(self._judge(voice_id.spoken(pcm, s.cfg.vad.hangover_ms))) if self.ids else None
        started = time.monotonic()
        other = early is False and not (busy or self.engaged()) and (await judged)[0] is False
        ev = await self._decode(pcm, proposal, check, other)
        print(f"[turn] queue={(started - ended) * 1000:.0f}ms decode={(time.monotonic() - started) * 1000:.0f}ms max_packet_gap={self.max_gap:.0f}ms", flush=True)
        heard = ev.text.strip()
        # "按" or "OK" are noise on their own, but an answer while a question is open.
        question = self.question()
        self.held = self.left(self.held)
        # "发送 … 等。": a word that takes something back is never noise while there is something to take back, waiting or being done
        waits = bool(self.held) or not r.is_idle

        def noise(t: str) -> bool:
            if self.held and re.fullmatch(r"\W*[A-Za-z0-9]+\W*", t) and _FOR_WORDS.search(self.held):  # "输入 … A"
                return False
            said = answer(question or "", strip_onset(t)) if question or waits else None
            return filler(t) and not NEGATIVE_PREFIX.fullmatch(normalized(t)) and not (said is not None and (question or said is False))
        if judged and not noise(heard) and not await self._admit((await judged)[0], heard, busy or self.engaged()):
            heard = ""
        elif since - self.missed_at < 3:
            self.missed_at = time.monotonic()  # still the same breath: "输入 … 嗯 … 呃 … 发送"
        bare = strip_onset(strip_name(strip_onset(strip_name(heard) or heard)) or heard)  # the name may come twice
        agreed = bool(question) and answer(question, bare) is True
        if judged and heard:
            mine, another = await judged
            grave = agreed and question.partition(":")[0] in ("money", "wipe", "command")  # to pay, to delete for good, or what the user himself wants to be asked about takes the user's own voice
            if mine is None and not (question or waits or busy or r.free.offers_to_send()) and filler(heard):  # a bump heard as "别" while idle
                heard = ""
            elif another and (agreed or ordered(bare) or guard.orders(bare)) or grave and mine is False:
                # Anybody may stop Ariel. Agreeing to send or delete, or ordering it, is for the user, and this was clearly another voice.
                await s.emit("say", text="这一声不像是你说的，没算数。要的话你再说一次，或者点「可以」。", ask=r.free.asked is not None)
                heard = ""
            elif grave and mine is None and since - self.sure_at > ENGAGED_S:  # a noise of a third of a second was heard as "对。"
                word = {"money": "买", "wipe": "删"}.get(question, "执行")
                await s.emit("say", text=f"太短了，没听准是不是你。要的话说长一点，比如“可以，{word}吧”，或者点「可以」。", ask=r.free.asked is not None)
                heard = ""
        if heard and not noise(heard) and not ev.final_available:
            self.unverified = True
        return "" if noise(heard) else heard, ev

    def _refusal(self, text: str, since: float) -> str:
        """Why these words are not acted on, or "". The name goes twice, as in the runtime: "Ariel，Ariel，发送"."""
        bare, asked = strip_onset(strip_onset(text)), self.question()
        if self.by_name and (asked or delicate(bare) or resumes(bare)):
            self.drop()  # it may have been "Ariel，不要删除"
            return "没认准是不是你的声音，这个先不做。"
        if since - self.missed_at < 3 and (ordered(bare) or resumes(bare) or (asked and answer(asked, bare) is True)):
            if asked and answer(asked, bare) is not True:
                self.drop()
            self.missed_at = time.monotonic() - 1.5  # said again after a moment, it is meant
            return "刚才有几个字没听清，先没动。要做的话再说一遍。"  # perhaps "先不 … 发送"
        return ""

    async def finish(self, pcm: bytes, gen: int, ended: float, proposal: asyncio.Task | None, audio_end: float, check: tuple[bytes, asyncio.Task] | None, since: float | None = None) -> None:
        s, r, v = self.s, self.s.runtime, self.s.vad
        early, busy, since = self.mine, self.busy, self.speaks_since if since is None else since
        async with self.lock:
            heard, ev = await self._heard(pcm, ended, proposal, check, early, busy, since)
            to_write = bool(_FOR_WORDS.search(self.held))  # "跟他说 … 不用了": that is what to tell him
            prefix = not to_write and NEGATIVE_PREFIX.fullmatch(normalized(heard or self.held)) is not None
            if prefix and heard:
                self.held, self.started, self.unverified = "", False, False
            if not self.held:
                self.held_since = since
            text = self.held = join_speech(self.held, heard)
        if prefix and heard:
            await self._not_done(True, "")  # stop now; let the model hear the whole correction if the user goes on
        decoded = time.monotonic()
        if gen != self.gen or v.in_speech:
            return
        if not text:
            return await self._nothing(gen)
        # The sound is over, the sentence may not be. What dangles is shown as unfinished until the time for more has passed.
        said = strip_onset(heard)  # "Ariel，停" stops too
        cancel = prefix or not to_write and (is_no(said) or answer("", said) is False) or bool(_CANCEL.fullmatch(said))
        fragment = incomplete(text) and not cancel
        await self.caption(text, not fragment)
        if gen != self.gen:
            return
        if not cancel:
            r.get_ready(text)
        silence = s.cfg.vad.hangover_ms
        if v.backend_name == "silero":
            silence = ((silence + 31) // 32) * 32
        delay = 0 if cancel and not prefix else wait_ms(text, silence_ms=silence)
        ready = ended + delay / 1000
        print(f"[voice] asr={ev.elapsed_ms:.0f}ms extra_hold={delay:.0f}ms", flush=True)
        await asyncio.sleep(max(0, ready - time.monotonic()))
        # A stalled microphone or event loop is not quiet. Ask for the actual sound, and stop as soon as a voice begins.
        while gen == self.gen and (getattr(v, "onset_pending", False) or self.audio_ms - audio_end < delay):
            if time.monotonic() - self.last_packet > GAP_S and self.last_packet:
                if prefix and time.monotonic() - self.last_packet < 5:  # keep the no until the pause or the rest is really heard
                    await asyncio.sleep(0.05)
                    continue
                self.held = ""
                if self.started and text == self.began:  # only the running order, no new words
                    return await self._nothing(gen)
                return await self._not_done(False, "声音断了一下，这句没听全。", lost=True)
            await asyncio.sleep(0.008)
        if gen != self.gen or v.in_speech:
            return
        print(f"[voice] deadline_late={max(0, time.monotonic() - max(ready, decoded)) * 1000:.0f}ms", flush=True)
        self.held = ""
        if prefix:
            return
        if not (text := self.left(text)):
            return await self._nothing(gen)
        self.committed = gen
        self.before_first, self.began, self.spent, self.committed_at = text, text, False, time.monotonic()
        if fragment:
            await self.caption(text, True)
        if self.blocked():
            return
        # "Incomplete" is a guess that only buys the user more time. Once that time has passed the words are a
        # request like any other: dropping them silently swallowed "回复好的" and whole dictated sentences.
        refused = "" if cancel else self._refusal(text, since)
        if cancel or refused or self.unverified:
            await self._not_done(cancel, refused)
        else:
            r.voice_known, r.said_at = self.known or self.ids is None, self.held_since
            await s.start_task(text, source="voice")

    async def _not_done(self, cancel: bool, refused: str, lost: bool = False) -> None:
        """Called off, or not sure enough. Either way the user has said something, and what was going on is not simply gone on with:
        the words that could not be made out may have been "先别发"."""
        s, r = self.s, self.s.runtime
        self.before_first = ""
        waited, running, stop = r.free.asked is not None, not r.is_idle, cancel or not self.by_name  # by name alone nobody else ends what the user has begun
        if cancel:
            r.call_off()
            if waited:
                await s.emit("say", text="好，不动。")
        else:
            if (lost or not refused) and not self.by_name:
                r.free.drop()  # it may have been a no to the open question
            r.free.not_ready()
            await s.emit("say", text=(refused or "还没能核对语音，先不操作。") + ("刚才那件也先停下了。" if running and stop else ""))
        if running and stop:
            await r.stop_current(reason="voice_cancelled")
        await self._go_on()
