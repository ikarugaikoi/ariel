"""One connection of the app (`/v1/session`): its microphone and its pictures come in, what Ariel does and says goes out.

    app -> brain   pictures and sound (binary: ">BdI" kind, time, number; then JPEG or 24 kHz mono PCM16), and
                   session.create  live.start  live.stop  control.set  input.text.append  dictation.set  dictation.near
                   media.frame.meta  media.frame.result  computer.command.results  computer.input.nack  tts.state  mic.state
    brain -> app   session.created  live.state  live.activity  live.transcript  say  focus.release  dictation.state  error
                   computer.label.updated  computer.commands  cursor.move  media.frame.request  display.target.updated
                   task.updated  tts.speak  tts.stop  asr.selected
"""
from __future__ import annotations

import asyncio
import io
import json
import math
import struct
import time
import uuid
from typing import Any

import numpy as np
from PIL import Image
from starlette.websockets import WebSocket, WebSocketDisconnect

from ..actions import fields, hands, mac, scope, screens
from ..agent.frames import Eyes, fit
from ..agent.history import HistoryStore, Keep
from ..agent.runtime import SUPERSEDED, Runtime
from ..audio import voice_id
from ..audio.gain import AutoGain
from ..audio.tts import Speaker, shown
from ..audio.vad import make_vad, rms_dbfs
from ..config import AppConfig
from ..llm.client import LLM
from ..types import EngineEvent, ScreenFrame
from .dictation import Dictation
from .remote import AppHands
from .voice_turn import VoiceTurn

HEADER = struct.Struct(">BdI")
RATE = 16000
A_PICTURE_S = 0.9    # so long a picture that was asked for may take
DOUBLE_ESC_S = 0.65
A_BREATH_MS = 400    # whoever goes on speaking is heard to do so again within this time


def resample(pcm: bytes, src: int, dst: int) -> bytes:
    """PCM16 mono, straight lines between the samples."""
    if src == dst or len(pcm) < 4:
        return pcm
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    n = max(1, round(len(x) * dst / src))
    out = np.interp(np.linspace(0, 1, n, endpoint=False), np.linspace(0, 1, len(x), endpoint=False), x)
    return np.clip(np.round(out), -32768, 32767).astype(np.int16).tobytes()


class AppSession:
    def __init__(self, ws: WebSocket, cfg: AppConfig, llm: LLM, asr: Any):
        self.ws, self.cfg, self.asr = ws, cfg, asr
        self.session_id = "s_" + uuid.uuid4().hex[:16]
        self._began, self._sending, self._gone = time.monotonic(), asyncio.Lock(), False
        self._background: set[asyncio.Task[Any]] = set()
        self.live_on = True
        self._label: tuple[str, str | None] = ("Listening", None)
        self.capabilities: set[str] = set()

        history = HistoryStore(cfg.context.runs_dir, cfg.context.desktop_memory_id, Keep.of(cfg.context))
        self.hands = AppHands(self)
        self.runtime = Runtime(cfg, llm=llm, executor=self.hands, history=history, eyes=Eyes(history, fresh=self._picture_now, shown=lambda: self._shown))
        self.runtime.on_event = self._on_event
        self.speaker = Speaker(lambda: cfg.tts, self.emit)

        # hearing
        self.vad = make_vad(cfg.vad)
        self.runtime.still_speaking = lambda: self.vad.in_speech
        self._gain, self._heard_sound = AutoGain(), False
        self._hears_itself = True  # Ariel's own voice from the speakers comes back in through the microphone: the app says when not
        self.voice = VoiceTurn(self)
        self.voice.ids = voice_id.shared(cfg.voice_id.model, cfg.voice_id.me)
        self.runtime.voice_blocked, self.runtime.voice_begun = self.voice.blocked, self.voice.begun
        self.dictation = Dictation(self)
        self._unheard_from: float | None = None  # called off in the middle of a sentence: since when (of the sound), until there is a pause

        # seeing
        self.display_id = 0
        self._shown: ScreenFrame | None = None            # the last picture that was sent, complete
        self._shown_seq = -1
        self._pictures: dict[int, tuple[bytes, float]] = {}  # number -> (JPEG, when it came), until it is said which display it is of
        self._asked: dict[str, asyncio.Future[ScreenFrame | None]] = {}
        self._pushed_at = 0.0
        self._looking: tuple[int, int] | None = None      # (display chosen, display the user's pointer was on then)

        # doing
        self._commands: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._command_no = self._task_no = 0
        self._task: dict[str, Any] | None = None  # what is being done, as the app shows it
        self._esc_at = 0.0

    # ---------------------------------------------------------------- out
    async def emit(self, kind: str, **data: Any) -> None:
        if self._gone:
            return
        text = json.dumps({"type": kind, "session": self.session_id, "ts": round(time.monotonic() - self._began, 6), "data": data}, allow_nan=False)
        async with self._sending:
            await self.ws.send_text(text)

    def _later(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        task.add_done_callback(lambda t: t.cancelled() or not (exc := t.exception()) or print(f"[ERROR] {type(exc).__name__}: {str(exc)[:200]}", flush=True))

    async def label(self, label: str, detail: str | None = None) -> None:
        if (label, detail) != self._label:
            self._label = (label, detail)
            await self.emit("computer.label.updated", label=label, **({"detail": detail} if detail else {}))

    async def at_rest(self) -> None:
        await self.label("Listening" if self.live_on else "Idle")

    async def say(self, text: str, ask: bool = False) -> None:
        if text := shown(text):
            print(f"[SAY] {text}", flush=True)
            await self.emit("say", text=text, ask=ask)
            await self.speaker.say(text)
            if self._task is not None:
                self._task["notes"].append(text)

    async def command(self, item: dict[str, Any], timeout: float = 30.0) -> str | None:
        """The app does it. What went wrong, or None."""
        self._command_no += 1
        cmd_id = f"{self.session_id}_{self._command_no}"  # a late word about a step of an earlier connection is about nothing here
        done = self._commands[cmd_id] = asyncio.get_running_loop().create_future()
        try:
            await self.emit("computer.commands", cmds=[{"cmd_id": cmd_id, **item}])
            result = await asyncio.wait_for(done, timeout)
            return None if result.get("ok") is True else str(result.get("error") or "the app could not do it")
        except TimeoutError:
            return "no acknowledgement"
        finally:
            self._commands.pop(cmd_id, None)

    @property
    def shows_cursor(self) -> bool:
        return self.cfg.agent.virtual_cursor and "virtual_cursor" in self.capabilities

    async def settings_changed(self) -> None:
        if not self.cfg.tts.enabled:
            await self.speaker.stop("tts_disabled")
        await self.emit("display.target.updated", display_target=self.cfg.agent.display_target)

    # ---------------------------------------------------------------- tasks, as the app lists them
    async def _on_event(self, ev: EngineEvent) -> None:
        if ev.type == "task.started":
            await self.label("Working", "Action")
        elif ev.type == "task.completed":
            self.voice.before_first = ""
            await self._close_task("done" if ev.data["status"] == "completed" else "stopped", ev.data["status"])
            await self.at_rest()
        elif ev.type == "task.stopped":
            if ev.data["reason"] != SUPERSEDED:
                self.voice.before_first = ""  # else it would come back joined to the next sentence, however much later
            await self._close_task("stopped", ev.data["reason"])
            if ev.data["reason"] != SUPERSEDED:
                await self.label("Listening" if self.live_on else "Paused")

    async def _close_task(self, state: str, outcome: str) -> None:
        task, self._task = self._task, None
        if task is not None:
            await self.emit("task.updated", **{**task, "state": state, "outcome": outcome})

    async def start_task(self, text: str, *, source: str) -> None:
        goal = text.strip()
        if not goal:
            return
        await self.speaker.stop("new_input")
        if source != "voice":
            self.runtime.voice_known, self.runtime.said_at = True, float("inf")
            self.voice.reset()
            await self.follow_the_user()
        await self.runtime.stop_current(reason=SUPERSEDED)  # first of all, so that the old task is closed and not the new one
        if source == "voice" and self.voice.blocked():
            return
        self._task_no += 1
        self._task = {"task_id": f"{self.session_id}_{self._task_no}", "title": goal, "state": "active", "notes": []}
        await self.emit("task.updated", **self._task)
        await self.label("Working", "Action")
        await self.runtime.submit_text(goal, source=source, wait=False)

    # ---------------------------------------------------------------- stopping
    async def silence(self, reason: str) -> None:
        """Nothing that was said or asked up to now counts any more."""
        self.runtime.call_off()
        self.voice.forget()
        await self.speaker.stop(reason)

    def skip_the_rest(self, on: bool = True) -> None:
        """Whatever ends in the middle of a sentence, the rest of it is no request of its own ("…把这个文件夹删掉")."""
        if not on:
            self._unheard_from = None
        elif self.vad.in_speech:  # else it stays as it is: Esc comes twice, from the brain's own ear for it and from the app
            self._unheard_from = self.voice.audio_ms
            self._later(self.emit("live.activity", who="user", active=False))
            self._later(self.voice.caption("", True))

    async def stop(self, reason: str, pause: bool = False) -> None:
        """The user stopped everything. `pause`: and does not want to be heard for now."""
        self.skip_the_rest()
        self.dictation.end(write=False, why=reason)
        await self.silence(reason)
        await self.runtime.stop_current(reason=reason)
        if pause and self.live_on:
            self.live_on = False
            await self.emit("live.state", on=False)
        await (self.label("Paused") if pause else self.at_rest())

    def _on_escape(self) -> None:
        now = time.monotonic()
        twice, self._esc_at = now - self._esc_at <= DOUBLE_ESC_S, now
        speaking = self.vad.in_speech and not self.dictation.takes_the_words
        if twice or speaking or not self.runtime.is_idle or self.voice.busy_hearing or self.speaker.speaking or self.runtime.free.asked is not None or self.runtime.free.offers_to_send():
            print(f"[ESC] {'twice' if twice else 'once'}: stopping", flush=True)
            self._later(self.stop("user_esc", pause=twice))

    async def _make_room(self) -> None:
        """The key for dictation was pressed: whatever Ariel was asked or doing ends here."""
        await self.silence("dictation")
        await self.runtime.stop_current(reason="dictation")
        self.runtime.set_soft_pause(False)

    # ---------------------------------------------------------------- pictures
    def _complete(self, seq: Any, data: dict[str, Any]) -> ScreenFrame | None:
        """The picture with this number, now that it is known which display it is of and where that is."""
        came = self._pictures.pop(seq, None) if isinstance(seq, int) else None
        if came is None:
            return None
        jpeg, at = came
        display, bounds = data.get("display"), data.get("display_bounds")
        try:
            with Image.open(io.BytesIO(jpeg)) as im:
                frame = ScreenFrame(jpeg, im.width, im.height, seq, at, tuple(int(v) for v in bounds) if isinstance(bounds, list) and len(bounds) == 4 else None,
                                    display if isinstance(display, int) and display > 0 else self.display_id or None)
        except (OSError, TypeError, ValueError):
            return None
        if seq < self._shown_seq and frame.display_id != self.display_id:
            return None  # late, and of the display that was watched before
        frame = fit(frame, max(640, self.cfg.agent.watch_max_edge))
        if seq >= self._shown_seq:
            self._shown, self._shown_seq, self.display_id = frame, seq, frame.display_id or 0
            screens.current = self.display_id
        return frame

    async def _picture_now(self) -> ScreenFrame | None:
        """The app takes one now."""
        request = "fr_" + uuid.uuid4().hex[:16]
        came = self._asked[request] = asyncio.get_running_loop().create_future()
        try:
            await self.emit("media.frame.request", request_id=request)
            return await asyncio.wait_for(came, A_PICTURE_S)
        except TimeoutError:
            print("[SCREEN] the picture that was asked for did not come", flush=True)
            return None
        finally:
            self._asked.pop(request, None)

    def _changed(self, frame: ScreenFrame, ratio: float) -> None:
        """The app has seen the screen change by this much of it."""
        agent, busy, now = self.cfg.agent, not self.runtime.is_idle, time.monotonic()
        heed = busy and ratio >= agent.active_stream_min_change_ratio and now - self._pushed_at >= agent.active_stream_min_interval_s
        if ratio > 0:
            self.runtime.eyes.note(frame, heed)
            self._pushed_at = now if heed else self._pushed_at

    async def look_at(self, display: int) -> bool:
        """Show Ariel this display until the user takes the pointer to another one."""
        all_ = await asyncio.to_thread(screens.displays)
        if display not in all_:
            return False
        self._looking = (display, screens.at(*mac.pointer_position(), all_))
        await self.emit("display.target.updated", display_target=f"id:{display}")
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            if self._shown is not None and self._shown.display_id == display:
                print(f"[SCREEN] now looking at display {display}", flush=True)
                return True
            await asyncio.sleep(0.03)
        print(f"[SCREEN] display {display} did not come into view", flush=True)
        await self.follow_the_user(force=True)
        return False

    async def follow_the_user(self, force: bool = False) -> None:
        """Back to the display the user has chosen, or to the pointer, once they have moved it to another one."""
        if self._looking is None:
            return
        if not force and screens.at(*mac.pointer_position(), await asyncio.to_thread(screens.displays)) in (0, self._looking[1]):
            return
        self._looking = None
        await self.emit("display.target.updated", display_target=self.cfg.agent.display_target)

    # ---------------------------------------------------------------- in
    async def _binary(self, raw: bytes) -> None:
        if len(raw) < HEADER.size:
            return
        kind, ts, seq = HEADER.unpack_from(raw)
        if not math.isfinite(ts) or ts < 0:
            return
        payload = raw[HEADER.size:]
        if kind == 1:
            self._pictures[seq] = (payload, time.time())
            for old in sorted(self._pictures)[:-16]:
                del self._pictures[old]
        elif kind == 2 and self.live_on and len(payload) % 2 == 0:
            await self._sound(resample(payload, 24000, RATE))

    async def _sound(self, pcm: bytes) -> None:
        loud = rms_dbfs(pcm)
        if not self._heard_sound and loud > -90.0:
            self._heard_sound = True
            print(f"[AUDIO] Live mic stream active (rms={loud:.1f} dBFS)", flush=True)
        if self.speaker.speaking and self._hears_itself and not self.vad.in_speech and loud < max(self.cfg.vad.speech_dbfs + 9.0, -26.0):
            return
        self.voice.packet(len(pcm) / 32)
        events = self.vad.feed(self._gain.apply(pcm, RATE))
        if self._unheard_from is not None:
            if not self.vad.in_speech and (events or self.voice.audio_ms - self._unheard_from > A_BREATH_MS):
                self._unheard_from = None
            return
        # A 40 ms packet may finish two windows: the longest piece of an unfinished sentence is enough.
        for n, ev in enumerate(events):
            if self.dictation.takes_the_words:  # they are for the field, not for Ariel
                await self._dictated(ev)
            elif ev.kind == "speech_start":
                print(f"[VAD] speech_start prob={ev.speech_prob}", flush=True)
                await self.speaker.stop("voice_barge_in")
                self.voice.start(ev.duration_ms)
                await self.follow_the_user()
                if not self.runtime.is_idle:
                    self.runtime.set_soft_pause(True)
                await self.emit("live.activity", who="user", active=True)
                await self.label("Listening")
            elif ev.kind == "speech_partial":
                self.voice.partial(ev.pcm, ev.duration_ms, last=not any(e.kind == "speech_partial" for e in events[n + 1:]))
            elif ev.kind == "speech_end":
                print(f"[VAD] speech_end duration={ev.duration_ms:.0f}ms bytes={len(ev.pcm)}", flush=True)
                await self.emit("live.activity", who="user", active=False)
                self.voice.ended(ev.pcm)
        if not self.dictation.takes_the_words:
            self.voice.tail()

    async def _dictated(self, ev: Any) -> None:
        if ev.kind == "speech_partial":
            return self.dictation.partial(ev.pcm)
        began = ev.kind == "speech_start"
        print("[VAD] speech_start dictation" if began else f"[VAD] speech_end duration={ev.duration_ms:.0f}ms dictation", flush=True)  # tests read this and make way
        self.dictation.began() if began else self.dictation.ended(ev.pcm)
        await self.emit("live.activity", who="user", active=began)

    async def _message(self, text: str) -> None:
        try:
            event = json.loads(text)
        except json.JSONDecodeError:
            return await self.emit("error", code="protocol", message="invalid JSON")
        d = event.get("data") if isinstance(event, dict) else None
        handler = self._HANDLERS.get(event.get("type")) if isinstance(d, dict) else None
        if handler is not None:
            await handler(self, d)

    async def _create(self, d: dict[str, Any]) -> None:
        self.capabilities = {str(c) for c in d.get("capabilities") or ()}
        self._control(d.get("mode") != "dry-run")
        await self.emit("session.created", session=self.session_id, provider=f"{self.cfg.llm.dialect}:{self.cfg.llm.model}")
        await self.emit("computer.label.updated", label=self._label[0])

    def _control(self, on: bool) -> None:
        self.hands.off = not on or self.cfg.agent.dry_run

    async def _set_control(self, d: dict[str, Any]) -> None:
        self._control(d.get("on") is True)
        if self.hands.off:
            await self.runtime.stop_current(reason="control_off")

    async def _frame_meta(self, d: dict[str, Any]) -> None:
        frame, ratio = self._complete(d.get("seq"), d), d.get("change_ratio")
        if frame is not None:
            self._changed(frame, min(1.0, float(ratio)) if isinstance(ratio, (int, float)) else 0.0)

    async def _frame_result(self, d: dict[str, Any]) -> None:
        came = self._asked.get(d.get("request_id"))
        frame = self._complete(d.get("seq"), d) if d.get("ok") is True else None
        if came is not None and not came.done():
            came.set_result(frame)

    async def _typed(self, d: dict[str, Any]) -> None:
        if text := str(d.get("text") or "").strip():
            self.voice.forget()
            await self.start_task(text, source="text")

    async def _live(self, d: dict[str, Any]) -> None:
        self.live_on = True
        self.skip_the_rest(False)
        self.vad.reset()
        self._later(self.asr.prewarm())
        await self.emit("live.state", on=True, provider=f"{self.vad.backend_name}+{self.asr.name}")
        await self.label("Listening")

    async def _mute(self, d: dict[str, Any]) -> None:
        self.dictation.end(why="microphone off")
        self.live_on = False
        await self.silence("live_stop")
        await self.runtime.stop_current(reason="live_stop")
        await self.emit("live.state", on=False)
        await self.label("Idle")

    async def _tts_state(self, d: dict[str, Any]) -> None:
        self.speaker.told(bool(d.get("speaking")))

    async def _mic_state(self, d: dict[str, Any]) -> None:
        self._hears_itself = d.get("hears_itself") is not False

    async def _dictation_key(self, d: dict[str, Any]) -> None:
        self.dictation.key(d.get("on") is True, str(d.get("app") or ""), str(d.get("name") or ""), self._make_room)

    async def _dictation_near(self, d: dict[str, Any]) -> None:
        self._later(asyncio.to_thread(fields.rouse, str(d.get("app") or "")))

    async def _results(self, d: dict[str, Any]) -> None:
        for r in d.get("results") or ():
            done = self._commands.get(r.get("cmd_id")) if isinstance(r, dict) else None
            if done is not None and not done.done():
                done.set_result(r)

    async def _nack(self, d: dict[str, Any]) -> None:
        kind = str(d.get("scope", "user"))
        await self.stop(f"nack:{kind}", pause=kind == "escape")

    _HANDLERS = {"session.create": _create, "control.set": _set_control, "media.frame.meta": _frame_meta, "media.frame.result": _frame_result, "input.text.append": _typed,
                 "live.start": _live, "live.stop": _mute, "tts.state": _tts_state, "dictation.set": _dictation_key, "dictation.near": _dictation_near, "computer.command.results": _results,
                 "computer.input.nack": _nack, "mic.state": _mic_state}

    async def run(self) -> None:
        scope.start()
        self.runtime.look_at = self.look_at
        await self.ws.accept()
        self._later(self.runtime.history.expire())
        loop = asyncio.get_running_loop()
        listening = await asyncio.to_thread(hands.watch, lambda: loop.is_closed() or loop.call_soon_threadsafe(self._on_escape))
        print(f"[HANDS] {'listening for' if listening else 'no permission to listen: going by the time of'} the user's clicks and keys", flush=True)
        try:
            while (msg := await self.ws.receive())["type"] != "websocket.disconnect":
                try:
                    if msg.get("bytes") is not None:
                        await self._binary(msg["bytes"])
                    elif msg.get("text") is not None:
                        await self._message(msg["text"])
                except WebSocketDisconnect:
                    raise
                except Exception as exc:  # one message that makes no sense is no reason to go deaf
                    print(f"[ERROR] {type(exc).__name__}: {str(exc)[:200]}", flush=True)
        except WebSocketDisconnect:
            pass
        finally:
            self._gone = True
            for waiting in (*self._commands.values(), *self._asked.values()):
                waiting.cancel()
            self.dictation.end(write=False, why="connection lost")
            self.voice.forget()
            await self.runtime.aclose()
            for task in self._background:
                task.cancel()
