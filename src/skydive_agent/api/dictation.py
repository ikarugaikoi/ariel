"""Dictation: what the user says goes into the text field as it was said. No model decides anything, nothing is sent.

The words stand in the field while they are spoken. What the quick recogniser guesses changes, so only the end that turned out
differently is taken back and typed again. Pieces are cut by pauses, but a piece alone is heard worse than a whole sentence and
each would get its own full stop: so the sound is collected and heard once more as a whole when the user has been quiet for a moment.
"""
from __future__ import annotations

import asyncio
import difflib
import os
import re
import time
from dataclasses import dataclass
from typing import Any

from ..actions import fields, hands
from ..audio import voice_id
from ..local_words import hotwords
from .voice_turn import filler

QUIET_S = 1.1      # so long without a word, then what was said is written
LONGEST_S = 30.0   # of sound decoded at once; more is written at the next pause, however short
IDLE_S = 120.0     # nobody has said anything: over by itself, a forgotten key must not write down the evening
FOREIGN_S = 0.7    # a guess without a Chinese character is not believed before there is so much sound
GAP = bytes(2 * 16 * 160)  # between two pieces, in place of the pause that was cut out


_HUM = re.compile(r"(^|[，。、！？；,.!?;\s])\s*[嗯呃]+(?:[，、。,.…\s]+|$)")  # standing alone; "嗯哼" and "嗯嗯声" are words


_STUTTER = (re.compile(r"([我你他她它这那就把])\1+"), re.compile(r"(这个|那个|就是|然后|因为|所以|我们|你们|他们)(?:[，,、\s]*\1)+"))
"""Only these, and by rule: the user's words in Claude (10,000 characters) have no hum and no "我我", but every "啊", "哦" and "还是还是"."""


_DANGLING = re.compile(
    r"(?:的时候|的话|然后|因为|所以|但是|不过|而且|如果|假如|就是说?|比如说?|或者|还是|以及|关于|对于|以为|觉得|认为|这个|那个|[把被给跟和与向从让叫往]"
    r"|[帮给替][我他她你].{0,4}[写说加回问发]一[句条段个]|把它"
    r"|(?:^|[。！？.!?])(?:打开|回到|点一下|搜一下|切到|告诉[他她它]|问一下))[。.]$")
"""The user stopped to think. The rule for requests (endpoint.incomplete) took the full stop from 47 of 199 of the user's sentences."""


def tidy(text: str, before: str) -> str:
    """The words as they go into the field after `before`: as they were said, without hums and stutter."""
    text = re.sub(r"\s+", " ", text).strip()
    while (new := _HUM.sub(r"\1", text)) != text:
        text = new
    for again in _STUTTER:
        text = again.sub(r"\1", text)
    if _DANGLING.search(text):  # "帮我写一句。" would have its full stop in the middle of the sentence
        text = text.rstrip("。.")
    if text and before and re.match(r"[A-Za-z0-9]", text) and re.search(r"[A-Za-z0-9.,!?;:]$", before):
        text = " " + text
    return text


@dataclass(eq=False)
class Piece:
    pcm: bytes
    keep: bool = True              # False: clearly somebody else's voice
    check: asyncio.Task | None = None


class Line:
    """The words of one piece as they stand in the field, before they are final."""
    BACK = 10  # a guess may take back so many characters; more is left to the good recogniser, or the text would flicker

    LATE_S = 0.25

    def __init__(self, talk: "Dictation"):
        self.d = talk
        self.live = ""            # typed for this piece, stands right before the caret
        self.base = ""            # the end of what stood there before it: another field may end in the same words
        self.off = False          # the user has put a hand to it: nothing is taken back any more in this piece
        self.blind = False        # macOS cannot say what stands in this field: only finished words go into it
        self.clear_at = 0.0       # presses up to then do not count, the key of the dictation itself for one
        self.next: str | None = None
        self.sure = False
        self.work: asyncio.Task | None = None

    def fresh(self):
        self.live, self.base, self.off, self.blind, self.next = "", "", False, False, None

    def key_was_ours(self):
        """The key that ends the dictation is a press too."""
        if hands.last_press() <= max(self.clear_at, time.time() - 0.6):
            self.clear_at = time.time()

    def guess(self, text: str, sure: bool = False):
        """Only the newest guess counts. `sure`: from the good recogniser, it may rewrite the whole piece."""
        self.next, self.sure = text, sure
        if self.work is None or self.work.done():
            self.work = self.d._job(self._follow())

    async def _follow(self):
        while self.next is not None:
            async with self.d.hand:
                text, sure, self.next = self.next, self.sure, None
                if text and self.d.on and not self.live and not self.off:
                    there = await asyncio.to_thread(fields.before_caret, self.d.app)
                    if there is None and not self.blind:  # asked again with the next guess: the program may just be waking up
                        print("[dictation] macOS does not show this field: only finished words go into it", flush=True)
                    self.blind, self.base = there is None, (there or "").replace("\u00a0", " ")[-20:]
                if text is not None and self.d.on and not self.d.closing and not self.off and not self.blind:
                    if not sure and self.live:
                        text = _grown(self.live, text)
                    same = len(os.path.commonprefix([self.live, text]))
                    if sure or len(self.live) - same <= self.BACK:
                        await self._put(self.d.app, text)

    async def final(self, app: str, text: str, round_: int) -> bool:
        """The words as they stay. Called off meanwhile (`round_`): `_close` takes away what stands there, so it must still be known."""
        self.next = None
        async with self.d.hand:
            ok = round_ != self.d.round or await self._put(app, text, last=True)
            if round_ != self.d.round:
                return True
            self.fresh()
            self.clear_at = time.time()
            return ok

    async def _put(self, app: str, text: str, last: bool = False) -> bool:
        live, round_ = self.live, self.d.round
        same = len(os.path.commonprefix([live, text]))
        back, more = len(live) - same, text[same:]
        if not back and not more:
            return True
        if live and not self.off:
            touched = hands.last_press() > self.clear_at
            stands: str | None = "changed"
            if not any(ord(c) > 0xFFFF for c in live[same:]):  # also when something is only added: a key pressed in the very moment of the last words goes unnoticed
                stands = await self._stands(app, _plain(self.base + live), 0 if touched else self.LATE_S, self.LATE_S * (4 * last or 1) if text else 0)
            if round_ != self.d.round:
                return True  # called off meanwhile; `_close` takes away what stands there
            if stands in (None, "marked") and not last:
                return True  # macOS cannot say just now, or not the place for it: this guess is left out, the next one asks again
            if stands != "as left":
                self.off = True
                print(f"[dictation] the field is not as it was left, nothing is taken back ({'a key or click of the user' if touched else 'nobody touched it'})", flush=True)
        if self.off and live:
            back, more = 0, _rest(live, text)  # only what comes after the words that stand there
            if not re.search(r"\w", more):  # sent with Enter in the middle of it: no lone full stop into the empty field
                return True
            marked = await asyncio.to_thread(fields.over_a_marked_text, app)
            if round_ != self.d.round:
                return True
            if marked:  # a text of the user's: the words would take its place
                print("[dictation] the user has marked a text, the rest is not written over it", flush=True)
                if last:
                    await self.d.s.emit("say", text=f"你选中了一段字，我怕盖掉它，这几个字没写进去：{more.strip()}")
                return True
        if error := await self.d.s.command({"do": "retype", "back": back, "text": more, "only_in": app}, 20.0):
            print(f"[dictation] NOT written: {error}", flush=True)
            return False
        hands.typed()
        self.live = live[:len(live) - back] + more
        return True

    async def _stands(self, app: str, words: str, patience: float, for_an_answer: float) -> str | None:
        """Do these words stand before the caret, "as left"? Or is it "changed", or a text "marked"? Right after they were typed, a
        program may still say what it held before, or name a caret that does not fit its text yet: that is no answer (None), and the
        last words wait longer for one, since with them the correction would be lost. To take a draft away nobody waits: the next
        dictation begins only after it."""
        began = time.monotonic()
        while True:
            there = await asyncio.to_thread(fields.before_caret, app)
            if there is not None and _plain(there).endswith(words):
                return "as left"
            if there is None and await asyncio.to_thread(fields.over_a_marked_text, app):
                return "marked"
            if time.monotonic() - began >= (patience if there is not None else for_an_answer):
                return None if there is None else "changed"
            await asyncio.sleep(0.03)


def _plain(s: str) -> str:
    return s.replace("\u00a0", " ").rstrip("\n")


def _alike(live: str, text: str) -> list[Any]:
    """What both have in common. They are the same sounds from the same beginning: a character or two that come up again much further
    on ("看下", "看这段代码然后下载") are something else, a longer piece is not (a name may be written much shorter or longer)."""
    found = difflib.SequenceMatcher(None, live.lower(), text.lower(), autojunk=False).get_matching_blocks()
    return [m for m in found if m.size > 3 or m.size and abs(m.a - m.b) <= max(4, len(live) // 4)]


def _grown(live: str, text: str) -> str:
    """What stands there as `live`, with what a mere guess has more. What was misheard before is put right once, in the next pause, by
    the good recogniser: "safari", "sfari", "Safari" one after the other looked like trembling. Only a guess that has hardly
    anything in common with it takes its place, when it knows more ("That" was the beginning of a Chinese sentence)."""
    if sum(m.size for m in _alike(live, text)) * 3 >= len(live):
        return live + _rest(live, text)
    return text if len(text) > len(live) else live


def _rest(live: str, text: str) -> str:
    """What of `text` was said after the words that stand there as `live`, although some of them turned out differently."""
    at = 0
    for m in _alike(live, text):
        at = m.b + m.size + (len(live) - m.a - m.size)
    return text[min(max(at, 0), len(text)):] if at else text[len(live):]


class Dictation:
    def __init__(self, session: Any):
        self.s = session
        self.wanted = False                 # what the key asked for last; `app` follows when what was going on has ended
        self.app = self.name = self.before = ""
        self.pieces: list[Piece] = []
        self.draft = ""
        self.speaking = False
        self.heard = self.agreed = ""       # the last guess, and what the last two had in common
        self.heard_at = 0.0
        self.lock = asyncio.Lock()          # one piece after the other goes into the field
        self.hand = asyncio.Lock()          # one change of the field after the other
        self.line = Line(self)
        self.round = 0                      # goes up when what was said is called off: what is still being finished is not written then
        self.closing = False                # the last piece is being finished: what is said now has to wait for its place
        self.wait: asyncio.Task | None = None
        self.guess: asyncio.Task | None = None
        self.watch: asyncio.Task | None = None
        self.waking: asyncio.Task | None = None
        self.deaf: set[str] = set()         # programs whose fields cannot be read, and the user knows
        self.jobs: set[asyncio.Task] = set()
        self.ahead: tuple[list[Piece], asyncio.Task] | None = None  # the finished words for just these pieces, on their way

    @property
    def on(self) -> bool:
        return bool(self.app)

    @property
    def takes_the_words(self) -> bool:
        """From the key on, also while what was going on is still being ended: they are no request to Ariel."""
        return self.on or self.wanted

    def _job(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.jobs.add(task)

        def done(t: asyncio.Task):
            self.jobs.discard(t)
            if not t.cancelled() and (exc := t.exception()):
                print(f"[dictation] {type(exc).__name__}: {str(exc)[:120]}", flush=True)
        task.add_done_callback(done)
        return task

    # MARK: on and off
    # Both are called while a message from the app is being handled, and the next message is only read afterwards. That one may be
    # "the words are in the field", so nothing here may wait for the app.

    def key(self, on: bool, app: str, name: str, prepare):
        self.wanted = on and bool(app)
        if self.wanted:
            self._job(self._begin(app, name or app, prepare))
        elif self.on:
            self.end()
        else:
            self._job(self._never_was(name))

    async def _never_was(self, name: str):
        """The app shows it as on until it is told otherwise, also when it ends before it has begun."""
        await self.s.emit("dictation.state", on=False, name=name)

    async def _begin(self, app: str, name: str, prepare):
        async with self.lock:               # what the last dictation still writes comes first
            if self.on:
                return
            try:
                if self.wanted:
                    await prepare()
            except Exception:
                self.wanted = False
                raise
            finally:
                if not self.wanted:  # ended before it began, or it could not begin
                    await self._never_was(name)
            if not self.wanted:
                return
            self.app, self.name, self.before = app, name, ""
            self._clear()
            self.s.skip_the_rest(False)
            self.line.fresh()
            self.line.clear_at = time.time()
            self.heard_at = time.monotonic()
            print(f"[dictation] on, into {name}", flush=True)
            await self.s.emit("dictation.state", on=True, name=name)
            self.watch = self._job(self._forgotten())
            if self.waking is None or self.waking.done():
                self.waking = self._job(self._wake(app, name))

    def end(self, write: bool = True, why: str = "key"):
        """`write`: what was said up to now still goes into the field, also the word being said while the key is pressed."""
        self.wanted = False
        self.round += not write  # also when it is off already: its last words may still be on their way
        if not self.on:
            return
        self.line.key_was_ours()
        self.s.skip_the_rest()
        vad = self.s.vad
        if write and vad.in_speech:
            self.pieces += [Piece(ev.pcm) for ev in vad.flush() if ev.kind == "speech_end" and ev.pcm]
        vad.reset()
        app, name, pieces = self.app, self.name, self.pieces if write else []
        ahead = self.ahead
        self.app = ""
        for task in (self.wait, self.guess, self.watch):
            if task and task is not asyncio.current_task():
                task.cancel()
        self._clear()
        self.ahead = ahead
        self._job(self._close(app, name, pieces, why, self.round))

    async def _close(self, app: str, name: str, pieces: list[Piece], why: str, round_: int):
        async with self.lock:
            await self._put(app, name, pieces, round_)
            if self.line.live:  # called off: the guess that stands there was never finished
                await self.line.final(app, "", self.round)
            print(f"[dictation] off ({why})", flush=True)
            await self.s.emit("dictation.state", on=False, name=name)
            await self.s.at_rest()

    async def _wake(self, app: str, name: str):
        """Words can only grow in a field that can be read: without that, one Delete too many could take the user's own."""
        if await asyncio.to_thread(fields.wake, app, lambda: self.app == app) or app in self.deaf or self.app != app:
            return
        self.deaf.add(app)  # said once
        await self.s.emit("say", text=f"我读不到 {name} 的输入框，字要等你停下来才写进去。先点一下那个框试试。")

    async def _forgotten(self):
        while self.on:
            await asyncio.sleep(1)
            if self.on and not self.speaking and not self.pieces and time.monotonic() - self.heard_at > IDLE_S:
                self.end(why="nobody spoke")
                await self.s.emit("say", text="两分钟没听到你说话，听写先停了。")

    def _clear(self):
        self.pieces, self.draft, self.speaking, self.ahead = [], "", False, None

    # MARK: sound

    def began(self):
        self.speaking, self.heard_at, self.heard, self.agreed = True, time.monotonic(), "", ""
        if self.wait:
            self.wait.cancel()

    def partial(self, pcm: bytes):
        """The quick model follows along, so that one sees it listening."""
        if self.guess and not self.guess.done():
            return

        async def look():
            ev = await self.s.asr.transcribe(pcm, 16000)
            if len(pcm) < FOREIGN_S * 32000 and not re.search(r"[\u4e00-\u9fff]", ev.text):
                return  # the first moments of Chinese were "But", "That" and "そういう"
            if self.on and self.speaking and (text := self._agreed(ev.text.strip())) and not filler(text):
                await self._guess(self.draft + (" " if self.draft and re.match(r"[A-Za-z0-9]", text) else "") + text)
        self.guess = self._job(look())

    def _agreed(self, heard: str) -> str:
        """What two guesses in a row have in common. The last syllable is a new word every tenth of a second ("あ", "That", "大い"):
        shown at once, 25 s of speech were rewritten 75 times."""
        both, self.heard = os.path.commonprefix([self.heard, heard]), heard
        both = re.sub(r"[A-Za-z]+$", "", both) if re.match(r"[A-Za-z]", self.heard[len(both):]) else both  # not half a word
        if self.agreed.startswith(both):
            return ""  # no news, or less than before: what stands there may well be right
        self.agreed = both
        return both

    def ended(self, pcm: bytes):
        self.speaking, self.heard_at = False, time.monotonic()
        piece = Piece(pcm)
        if ids := self.s.voice.ids:
            piece.check = self._job(self._whose(ids, piece))
        self.pieces.append(piece)
        if self.wait:
            self.wait.cancel()
        self.wait = self._job(self._settle())

    async def _whose(self, ids, piece: Piece):
        """The key says that the user dictates. So only what is clearly another voice, a film for example, is left out; a sentence
        that merely does not sound quite like the user is kept."""
        words = voice_id.spoken(piece.pcm, self.s.cfg.vad.hangover_ms)
        like = await asyncio.to_thread(ids.likeness, words)
        if like is not None and len(words) / 32 >= voice_id.SURE_MS and like < ids.threshold / 2:
            print(f"[dictation] another voice, left out (like={like:.2f})", flush=True)
            piece.keep = False

    async def _settle(self):
        """A pause: show the whole of it as heard so far, and write it once the pause has lasted."""
        if sum(len(p.pcm) for p in self.pieces) < LONGEST_S * 32000:
            pieces = list(self.pieces)
            # `_settle` is called off as soon as the user goes on. The good recogniser must not be: cut off in the middle it counts as
            # broken, and the quick one alone would hear the next sentences.
            try:
                self.draft = await asyncio.shield(self._job(self._decode(pieces)))
            except Exception:  # `_put` tries once more, and says so if it does not work either
                pass
            else:
                await self._guess(self.draft, True)
                self.ahead = pieces, self._job(self._finished(self.draft))  # in the pause, so that nobody waits for it
            await asyncio.sleep(max(0.0, self.heard_at + QUIET_S - time.monotonic()))
        self._job(self._write())  # not called off any more when the user goes on speaking

    async def _write(self):
        async with self.lock:
            pieces, app, name, round_ = self.pieces, self.app, self.name, self.round
            if not app:
                return
            self.pieces, self.draft, self.closing = [], "", True
            try:
                ok = await self._put(app, name, pieces, round_)
            finally:
                self.closing = False
        if not ok and self.on:
            self.end(write=False, why="not written")

    # MARK: words

    async def _decode(self, pieces: list[Piece]) -> str:
        pcm = GAP.join(p.pcm for p in pieces if p.keep)
        if not pcm:
            return ""
        text = (await self.s.asr.transcribe_final(pcm, 16000)).text.strip()
        return "" if filler(text) else text

    async def _finished(self, heard: str) -> str:
        """As it goes into the field: the hums out, and what was heard wrong put right by the sense of the sentence."""
        text = tidy(heard, self.before)
        if len(text) < 4:
            return text
        better = tidy(await self.s.runtime.llm.proofread(text.strip(), self.before, hotwords()), self.before)
        if better != text:
            print(f"[dictation] put right: {text.strip()[:60]!r} -> {better.strip()[:60]!r}", flush=True)
        return better or text

    async def _put(self, app: str, name: str, pieces: list[Piece], round_: int) -> bool:
        """Into the field. Not through the checks for requests: the user points at the field and speaks the words. The app looks
        once more whether it is still the same program in front, and types."""
        if checks := [p.check for p in pieces if p.check]:
            await asyncio.wait(checks, timeout=1.0)
        try:
            text = await (self.ahead[1] if self.ahead and self.ahead[0] == [p for p in pieces if p.keep] == pieces else self._finished(await self._decode(pieces)))
        except Exception as exc:  # and the dictation goes on, or ends as it should
            print(f"[dictation] {type(exc).__name__}: {str(exc)[:120]}", flush=True)
            await self.s.emit("say", text="语音识别出了问题，刚才那段没写进去。")
            text = ""
        if round_ != self.round:
            return True  # called off meanwhile; `_close` takes the guess away
        if not text:
            return await self.line.final(app, "", round_)  # it was only a noise: the guess goes again
        ok = await self.line.final(app, text, round_)
        if round_ != self.round:
            return True
        print(f"[dictation] {sum(len(p.pcm) for p in pieces) / 32000:.1f}s, {len(text)} characters, {'written' if ok else 'NOT written'}", flush=True)
        if ok:
            self.before = (self.before + text)[-40:]
        else:
            await self.s.emit("say", text=f"这段没写进 {name}：{text.strip()}")
        return ok

    async def _guess(self, text: str, sure: bool = False):
        """While it is being said: into the field. Never beside the ball, the user looks at the field."""
        if self.closing or not self.on:
            return
        if not self.line.off:
            self.line.guess(tidy(text, self.before).rstrip("。."), sure)  # the end is not known yet
