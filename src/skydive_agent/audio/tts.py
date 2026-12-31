# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""Answers read aloud, if the user wants that: by the Mac's own voice, or by an OpenAI-style /v1/audio/speech. The app plays it."""
from __future__ import annotations

import asyncio
import base64
import re
import time
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

import httpx

from ..config import LOOPBACK, TTSConfig

_TAGS = re.compile(r"</?(?:tool_call|tool_response|think|thought|im_start|im_end|asr_text)>|<\|[^|>]{1,24}\|>", re.I)


def shown(raw: str) -> str:
    """As it is shown: without marks that are the model's own, and without quotes around the whole."""
    s = _TAGS.sub("", raw or "").strip()
    return s[1:-1].strip() if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'" else s


def spoken(raw: str, most: int = 420) -> str:
    """As it is said: no code, no addresses, no markdown."""
    s = re.sub(r"```[\s\S]*?```", " ", shown(raw))
    s = re.sub(r"https?://\S+", " ", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s))
    s = re.sub(r"\s+", " ", re.sub(r"`([^`]+)`", r"\1", s).replace("**", "").replace("__", "").replace("#", " ")).strip()
    if len(s) <= most:
        return s
    return s[:most].rsplit(" ", 1)[0] if " " in s[:most] else s[:most]


async def synthesize(text: str, cfg: TTSConfig, http: httpx.AsyncClient | None = None) -> tuple[bytes, str]:
    """(sound, its type) from the service in the settings."""
    client = http or httpx.AsyncClient(timeout=httpx.Timeout(cfg.timeout_s, connect=5.0), trust_env=urlsplit(cfg.endpoint).hostname not in LOOPBACK)
    try:
        res = await client.post(cfg.endpoint, headers={"Authorization": f"Bearer {key}"} if (key := cfg.api_key()) else {}, json={
            "model": cfg.model or "tts-1", "input": text, "voice": cfg.voice or "alloy", "speed": max(0.5, min(2.0, float(cfg.rate or 1.0))), "response_format": "wav"})
        if res.status_code >= 400:
            raise RuntimeError(f"TTS HTTP {res.status_code}: {res.text[:180]}")
        kind = res.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        return res.content, kind if kind.startswith("audio/") else "audio/wav"
    finally:
        if http is None:
            await client.aclose()


class Speaker:
    """Reads one answer at a time, and falls silent at once when the user speaks or stops it."""

    def __init__(self, cfg: Callable[[], TTSConfig], emit: Callable[..., Awaitable[None]]):
        self.cfg, self.emit = cfg, emit
        self._task: asyncio.Task[Any] | None = None
        self._until = 0.0          # about so long it takes; the app says when it really is over
        self.app_speaks = False    # what the app says of it

    @property
    def speaking(self) -> bool:
        return self.app_speaks or time.monotonic() < self._until

    def told(self, speaking: bool) -> None:
        self.app_speaks = speaking
        if not speaking:
            self._until = 0.0

    async def say(self, text: str) -> None:
        cfg = self.cfg()
        if not cfg.enabled or not (text := spoken(text)):
            return
        await self.stop("new_reply")
        self._until = time.monotonic() + min(14.0, max(1.5, len(text) * 0.22 / max(0.5, float(cfg.rate or 1.0))))
        if cfg.mode.strip().lower() == "http":
            self._task = asyncio.create_task(self._from_service(text, cfg))
        else:
            await self._native(text, cfg)

    async def _native(self, text: str, cfg: TTSConfig) -> None:
        await self.emit("tts.speak", mode="native", text=text, rate=float(cfg.rate), voice=cfg.voice)

    async def _from_service(self, text: str, cfg: TTSConfig) -> None:
        try:
            sound, kind = await synthesize(text, cfg)
            await self.emit("tts.speak", mode="http", text=text, audio_base64=base64.b64encode(sound).decode(), mime_type=kind, rate=float(cfg.rate), voice=cfg.voice)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[TTS] HTTP synthesis failed ({exc}); the Mac's own voice reads it", flush=True)
            await self._native(text, cfg)

    async def stop(self, reason: str) -> None:
        busy = self.speaking or self._task is not None and not self._task.done()
        if self._task is not None:
            self._task.cancel()
            self._task = None
        self.told(False)
        if busy:
            await self.emit("tts.stop", reason=reason)
