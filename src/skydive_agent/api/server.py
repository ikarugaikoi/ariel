# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""The local API on 127.0.0.1: the app's connection (session.py), the settings, and one sentence for Ariel from another program.

    /v1/session        the app (WebSocket)
    /v1/input/text     {"text": ..., "wait": true, "session_id": ...}: the same as saying it to the ball
    /v1/control/stop   /v1/config   /v1/asr/models   /v1/asr/models/select   /v1/history   /v1/shutdown   /health
"""
from __future__ import annotations

import asyncio
import signal
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket

from ..actions import guard
from ..audio import models
from ..audio.asr import ASR
from ..config import AppConfig, clean
from ..llm.client import LLM, of_the_user
from ..llm.local_server import wake
from .security import LocalOriginGuard
from .session import AppSession


class Brain:
    """What all connections share: the settings, the model that thinks and the one that hears."""

    def __init__(self, cfg: AppConfig, llm: LLM | None = None, asr: ASR | None = None):
        self.cfg, self.llm, self.asr = cfg, llm or LLM(cfg.llm), asr or ASR(cfg.asr)
        self.sessions: dict[str, AppSession] = {}
        self.began = time.time()
        self._keys: dict[str, str] = {}  # address -> the key that was given for it: no other server gets to see it
        self._jobs: set[asyncio.Task[Any]] = set()
        self._ear = ""  # the recogniser that was chosen last, while it is being fetched and loaded

    def job(self, coro: Any) -> None:
        async def quietly() -> None:
            try:
                await coro
            except Exception as exc:
                print(f"[ERROR] {type(exc).__name__}: {str(exc)[:200]}", flush=True)
        task = asyncio.create_task(quietly())
        self._jobs.add(task)
        task.add_done_callback(self._jobs.discard)

    @asynccontextmanager
    async def life(self, _app: Starlette):
        self.job(self.asr.prewarm())
        self.job(wake(self.cfg.llm))
        try:
            yield
        finally:
            for task in self._jobs:
                task.cancel()
            await self.asr.aclose()
            await self.llm.aclose()

    def ball(self, wanted: Any = None) -> AppSession | None:
        """The connection that is meant; without a name the last one that was made."""
        return self.sessions.get(str(wanted)) if wanted else next(reversed(self.sessions.values()), None)

    # ---------------------------------------------------------------- the settings
    def settings(self) -> dict[str, Any]:
        c = self.cfg
        return {
            "virtual_cursor": c.agent.virtual_cursor,
            "llm": {"dialect": c.llm.dialect, "base_url": c.llm.base_url, "model": c.llm.model, "has_api_key": bool(c.llm.api_key()), "own": of_the_user(c.llm)},
            "asr": {"mode": c.asr.mode, "local_profile": models.known(c.asr.local_profile), "endpoint": c.asr.endpoint, "model": c.asr.model, "has_api_key": bool(c.asr.api_key())},
            "tts": {"enabled": c.tts.enabled, "mode": c.tts.mode, "endpoint": c.tts.endpoint, "model": c.tts.model, "voice": c.tts.voice, "rate": c.tts.rate, "has_api_key": bool(c.tts.api_key())},
            "capture": {"max_edge": c.agent.watch_max_edge, "jpeg_quality": c.agent.jpeg_quality, "display_target": c.agent.display_target},
        }

    def hear_with(self, name: str) -> None:
        """Downloaded first if need be; until then the one before goes on. The last choice counts."""
        if self._ear == name:  # Save while the picker's download is still running
            return
        self._ear = name

        async def fetch_and_use() -> None:
            try:
                await asyncio.to_thread(models.fetch, name, self.cfg.asr.local_model_dir)
                if self._ear != name:
                    return
                ready = await self.asr.prewarm(name)
            except Exception:
                if self._ear == name:
                    self._ear = ""
                    if s := self.ball():
                        await s.emit("error", code="asr", message="这个语音模型没加载成功，继续用原来的。")
                raise
            if self._ear != name:
                return
            self._ear = ""
            self.asr.local = ready
            self.cfg.asr.mode, self.cfg.asr.local_profile = "local", name
            if s := self.ball():
                await s.emit("asr.selected", profile=name)
        self.job(fetch_and_use())

    async def change(self, body: dict[str, Any]) -> None:
        """Only what is given changes. All of it is read before any of it counts."""
        def part(name: str) -> dict[str, Any]:
            return body[name] if isinstance(body.get(name), dict) else {}

        def text(d: dict[str, Any], key: str) -> str | None:
            return clean(d[key]) or None if isinstance(d.get(key), str) else None
        c, llm, asr, tts, capture = self.cfg, part("llm"), part("asr"), part("tts"), part("capture")
        new = {k: v for k in ("dialect", "base_url", "model") if (v := text(llm, k))}
        thinker = replace(c.llm, **new)
        if isinstance(llm.get("api_key"), str):
            thinker.set_key(llm["api_key"])
        elif thinker.base_url != c.llm.base_url:
            self._keys[c.llm.base_url] = c.llm.api_key() or ""
            thinker.api_key_env, thinker.api_key_cleared, thinker.api_key_value = "", False, self._keys.get(thinker.base_url, "")
        rate = float(tts["rate"]) if isinstance(tts.get("rate"), (int, float)) else None
        if thinker != c.llm:
            for s in self.sessions.values():  # nothing that was asked of the one is answered or done by the other
                await s.runtime.stop_current(reason="another_model")
            elsewhere = of_the_user(c.llm) and not of_the_user(thinker)
            c.llm = thinker
            self.llm.use(thinker)
            for s in self.sessions.values() if elsewhere else ():
                s.runtime.free.forget()
            self.job(wake(thinker))
        if text(asr, "mode") == "http":
            self._ear = ""  # no late download may switch back
        elif (v := text(asr, "local_profile")) and (text(asr, "mode") or c.asr.mode) == "local":
            if models.known(v) != models.known(c.asr.local_profile) or c.asr.mode != "local":
                self.hear_with(models.known(v))
                asr = {**asr, "mode": c.asr.mode}  # keep the working recogniser until then
        for section, given in ((c.asr, asr), (c.tts, tts)):
            before = section.endpoint
            for key in ("mode", "endpoint", "model"):
                if v := text(given, key):
                    setattr(section, key, v)
            if isinstance(given.get("api_key"), str):
                section.set_key(given["api_key"])
            elif section.endpoint != before:
                section.set_key("")
        if isinstance(tts.get("enabled"), bool):
            c.tts.enabled = tts["enabled"]
        if isinstance(tts.get("voice"), str):
            c.tts.voice = tts["voice"].strip()
        if rate is not None:
            c.tts.rate = round(max(0.5, min(2.0, rate)), 2)
        if isinstance(body.get("virtual_cursor"), bool):
            c.agent.virtual_cursor = body["virtual_cursor"]
        if v := text(capture, "display_target"):
            c.agent.display_target = v
        for s in list(self.sessions.values()):
            await s.settings_changed()
        self.job(self.asr.prewarm())


async def _body(req: Request) -> dict[str, Any]:
    try:
        body = await req.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _refused(why: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": why}, status_code=status)


def create_app(cfg: AppConfig, *, llm: LLM | None = None, asr: ASR | None = None) -> Starlette:
    brain = Brain(cfg, llm, asr)

    async def health(_req: Request) -> JSONResponse:
        ball = brain.ball()
        return JSONResponse({"state": "no app" if ball is None else "idle" if ball.runtime.is_idle else "running", "current_goal": ball.runtime.goal if ball else None, "uptime_s": round(time.time() - brain.began, 1),
                             "dialect": cfg.llm.dialect, "model": cfg.llm.model, "llm_base_url": cfg.llm.base_url, "asr": brain.asr.name, "sessions": list(brain.sessions)})

    async def config(req: Request) -> JSONResponse:
        if req.method == "POST":
            await brain.change(await _body(req))
        return JSONResponse(brain.settings())

    async def input_text(req: Request) -> JSONResponse:
        body = await _body(req)
        text, ball = body.get("text"), brain.ball(body.get("session_id"))
        if not isinstance(text, str) or not text.strip():
            return _refused("missing non-empty text")
        if ball is None:
            return _refused("Ariel's app is not connected", 409)
        guard.fence = str(body.get("fence") or "")  # a test on the real Mac may touch this app only
        try:
            await ball.start_task(text, source="text")
            return JSONResponse(await ball.runtime.finished() if body.get("wait", True) else {"status": "started"})
        finally:
            if body.get("wait", True):
                guard.fence = ""

    async def control_stop(req: Request) -> JSONResponse:
        if (ball := brain.ball((await _body(req)).get("session_id"))) is not None:
            await ball.stop("user_stop")
        return JSONResponse({"ok": True})

    async def history(req: Request) -> PlainTextResponse:
        ball = brain.ball()
        return PlainTextResponse(ball.runtime.history.read_tail(int(req.query_params.get("lines", "80"))) if ball else "")

    async def asr_models(_req: Request) -> JSONResponse:
        return JSONResponse({"local_profiles": await asyncio.to_thread(models.listed, cfg.asr)})

    async def select_asr_model(req: Request) -> JSONResponse:
        """Downloaded first if need be; until then the one before goes on."""
        name = str((await _body(req)).get("profile") or "").strip().lower()
        if name not in models.PROFILES:
            return _refused(f"unknown profile: {name!r}")

        brain.hear_with(name)
        return await asr_models(req)

    async def shutdown(req: Request) -> JSONResponse:
        if brain.sessions and not (await _body(req)).get("force"):
            return _refused("other_active_sessions", 409)
        asyncio.get_running_loop().call_later(0.08, signal.raise_signal, signal.SIGINT)
        return JSONResponse({"ok": True})

    async def session(ws: WebSocket) -> None:
        one = AppSession(ws, cfg, brain.llm, brain.asr)
        brain.sessions[one.session_id] = one
        try:
            await one.run()
        finally:
            del brain.sessions[one.session_id]

    app = Starlette(
        routes=[
            Route("/health", health), Route("/v1/config", config, methods=["GET", "POST"]), Route("/v1/input/text", input_text, methods=["POST"]),
            Route("/v1/control/stop", control_stop, methods=["POST"]), Route("/v1/history", history), Route("/v1/asr/models", asr_models),
            Route("/v1/asr/models/select", select_asr_model, methods=["POST"]), Route("/v1/shutdown", shutdown, methods=["POST"]), WebSocketRoute("/v1/session", session),
        ],
        lifespan=brain.life,
        middleware=[Middleware(LocalOriginGuard, allowed_hosts=cfg.server.allowed_hosts, allowed_origins=cfg.server.allowed_origins)],
    )
    app.state.brain = brain
    return app
