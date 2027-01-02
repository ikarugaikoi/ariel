# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""What was said. A quick recogniser on this Mac (or a service) writes along while somebody speaks; a better one listens to the
finished sentence once more (final_asr.py)."""
from __future__ import annotations

import asyncio
import io
import os
import re
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import numpy as np

from ..config import LOOPBACK, ASRConfig
from ..local_words import _apps, fix_transcript
from . import models
from .final_asr import FinalASR, choose

_PREFIX = re.compile(r"^(?:language\s+[^<\r\n]{1,32})?<asr_text>", re.I)
_TAGS = re.compile(r"<\|[^|>]{1,24}\|>|</asr_text>$", re.I)


@dataclass(frozen=True)
class Heard:
    text: str
    elapsed_ms: float = 0.0
    final_available: bool = True  # False: the better recogniser is there, but had nothing to say to it


def tidy(raw: str) -> str:
    """Without the marks some models leave in it, and with the user's own words put right."""
    return fix_transcript(_TAGS.sub("", _PREFIX.sub("", raw.strip())).strip())


class Local:
    """SenseVoice, Paraformer or Whisper through sherpa-onnx."""

    def __init__(self, cfg: ASRConfig, profile: str | None = None):
        self.cfg = cfg
        self.profile = models.known(profile or cfg.local_profile)
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return f"local:{self.profile}"

    def load(self) -> Any:
        cfg = self.cfg
        with self._lock:
            if self._model is not None:
                return self._model
            import sherpa_onnx
            began, folder, make = time.perf_counter(), models.fetch(self.profile, cfg.local_model_dir), sherpa_onnx.OfflineRecognizer
            more = {"num_threads": max(2, min(4, os.cpu_count() or 4)), "debug": False}
            at = {f: str(folder / f) for f in models.PROFILES[self.profile].files}
            kind = models.PROFILES[self.profile].kind
            if kind == "paraformer":
                self._model = make.from_paraformer(paraformer=at["model.int8.onnx"], tokens=at["tokens.txt"], **more)
            elif kind == "whisper":
                self._model = make.from_whisper(encoder=at["small-encoder.int8.onnx"], decoder=at["small-decoder.int8.onnx"], tokens=at["small-tokens.txt"], language=cfg.language, task="transcribe", **more)
            else:
                self._model = make.from_sense_voice(model=at["model.int8.onnx"], tokens=at["tokens.txt"], language=cfg.language, use_itn=True, **more)
            print(f"[ASR] Loaded {self.profile} in {(time.perf_counter() - began) * 1000:.0f}ms", flush=True)
            return self._model

    def _listen(self, pcm: bytes, rate: int) -> str:
        if len(pcm) < 320:
            return ""
        model = self.load()
        with self._lock:
            stream = model.create_stream()
            stream.accept_waveform(rate, np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0)
            model.decode_stream(stream)
            text, event = tidy(str(stream.result.text or "")), str(getattr(stream.result, "event", "") or "")
        if event and "Speech" not in event and len(re.sub(r"\W", "", text)) <= 4:
            print(f"[ASR] ignored {event}: {text!r}", flush=True)
            return ""
        return text

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        return await asyncio.to_thread(self._listen, pcm, rate)


class Service:
    """An OpenAI-style /v1/audio/transcriptions."""

    def __init__(self, cfg: ASRConfig, http: httpx.AsyncClient | None = None):
        self.cfg, self._http = cfg, http

    @property
    def name(self) -> str:
        return f"http:{self.cfg.model}"

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        cfg, sound = self.cfg, io.BytesIO()
        with wave.open(sound, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        if self._http is None:
            self._http = httpx.AsyncClient(trust_env=urlsplit(cfg.endpoint).hostname not in LOOPBACK)
        res = await self._http.post(cfg.endpoint, headers={"Authorization": f"Bearer {key}"} if (key := cfg.api_key()) else {}, timeout=httpx.Timeout(cfg.timeout_s, connect=5.0),
                                    data={"model": cfg.model, **({"language": cfg.language} if cfg.language else {})}, files={"file": ("utterance.wav", sound.getvalue(), "audio/wav")})
        if res.status_code >= 400:
            raise RuntimeError(f"ASR HTTP {res.status_code}: {res.text[:200]}")
        try:
            told = res.json()
        except ValueError:
            told = res.text
        return tidy(str(told.get("text") or "") if isinstance(told, dict) else str(told))


class ASR:
    """The quick one that is chosen, and the better one behind it."""

    def __init__(self, cfg: ASRConfig):
        self.cfg = cfg
        self.local, self._http = Local(cfg), Service(cfg)
        self._final: FinalASR | None = None

    @property
    def _way(self) -> Any:
        return self._http if self.cfg.mode.strip().lower() == "http" else self.local

    @property
    def name(self) -> str:
        return self._way.name

    async def prewarm(self, profile: str | None = None) -> Local:
        """A new choice loads beside the one that is still listening."""
        local = Local(self.cfg, profile) if profile and profile != self.local.profile else self.local
        if profile or self._way is self.local:
            await asyncio.to_thread(local.load)
        await asyncio.to_thread(_apps)  # their names are needed with the first words; reading them takes 0.2 s
        python, model = (Path(p).expanduser() for p in (self.cfg.final_python or "-", self.cfg.final_model or "-"))
        if self._final is None and self.cfg.final_model:
            if python.is_file() and model.is_dir():
                self._final = FinalASR(python, model)
                self._final.start()
            else:
                print(f"[ASR] the better recogniser is not on this Mac, the quick one alone listens: {python if not python.is_file() else model}", flush=True)
                self.cfg.final_model = ""
        return local

    async def transcribe(self, pcm: bytes, rate: int) -> Heard:
        began = time.perf_counter()
        return Heard(await self._way.transcribe(pcm, rate), (time.perf_counter() - began) * 1000)

    async def draft(self, pcm: bytes) -> tuple[str, list[int]]:
        """What the better one makes of an unfinished sentence, and the form in which it can go on from there."""
        answer = await self._final.request(pcm, proposal=True) if self._final is not None else {}
        return fix_transcript(answer.get("text", ""), quick=False), answer.get("tokens", [])

    async def transcribe_final(self, pcm: bytes, rate: int, *, draft: list[int] | None = None) -> Heard:
        """Both at once. The quick one keeps its veto on noise."""
        if self._final is None or self._final.given_up or rate != 16000:
            return await self.transcribe(pcm, rate)
        began = time.perf_counter()
        quick, answer = await asyncio.gather(self._way.transcribe(pcm, rate), self._final.request(pcm, draft=draft))
        if len(re.sub(r"\W", "", quick)) >= 2:
            quick = choose(quick, fix_transcript(answer.get("text", ""), quick=False))
        return Heard(quick, (time.perf_counter() - began) * 1000, bool(answer.get("text")))

    async def aclose(self) -> None:
        if self._final is not None:
            await self._final.aclose()


class MockASR(ASR):
    """Always hears the same. For tests."""
    name = "mock"

    def __init__(self, text: str = ""):
        super().__init__(ASRConfig(mode="mock"))
        self.text, self.calls = text, 0

    async def prewarm(self, profile: str | None = None) -> Local:
        return self.local

    async def transcribe(self, pcm: bytes, rate: int) -> Heard:
        self.calls += 1
        return Heard(self.text, 1.0)
