# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""The connection to the model that is chosen, and the short questions asked of it.

Which model that is may change between two questions, never within one: the settings are replaced as a whole (`use`), and
whoever asks takes them once at the beginning.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from typing import Any
from urllib.parse import urlsplit

import httpx

from .. import proofread
from ..config import LOOPBACK, LLMConfig, clean
from . import claude

NEAR_S, FAR_S = 5.0, 2.0  # so long may it take to reach a server on this Mac; one elsewhere (what is not reached by then is not there)


def host_of(cfg: LLMConfig) -> str:
    return urlsplit(cfg.base_url).hostname or ""


def on_this_mac(cfg: LLMConfig) -> bool:
    return not cfg.claude and host_of(cfg) in LOOPBACK


def of_the_user(cfg: LLMConfig) -> bool:
    """On this Mac, or the server at home that the user has named: half sentences may go there."""
    return on_this_mac(cfg) or not cfg.claude and bool(cfg.own_server) and cfg.base_url.rstrip("/") == cfg.own_server.rstrip("/")


def payload(cfg: LLMConfig, messages: list[dict[str, Any]], most: int, *, thinks: str = "off", tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The question in the OpenAI format. Only a Qwen is told how much to think: other servers may refuse words they do not know."""
    out: dict[str, Any] = {"model": cfg.model, "messages": messages}
    if tools is not None:
        out["tools"] = tools
    else:
        out["stream"] = False
    out["max_tokens"] = most
    if cfg.dialect.strip().lower() == "qwen4":
        level = {"reasoning_effort": thinks} if thinks != "off" else {}
        out |= {"temperature": 0, "chat_template_kwargs": {"enable_thinking": thinks != "off", **level}, **level}
    return out


def words(message: dict[str, Any]) -> str:
    """What was said, without the thoughts some servers leave in it."""
    return re.sub(r"(?s)<think>.*?</think>", "", message.get("content") or "").strip()


class LLM:
    def __init__(self, cfg: LLMConfig, http: httpx.AsyncClient | None = None):
        self.cfg = cfg
        self._near = http or httpx.AsyncClient(trust_env=False)  # past any proxy that is set for the rest of the Mac
        self._far = http or httpx.AsyncClient()
        self._once = Once()

    def use(self, cfg: LLMConfig) -> None:
        if cfg.base_url != self.cfg.base_url:
            self._once = Once()
        self.cfg = cfg

    async def chat(self, cfg: LLMConfig, question: dict[str, Any], timeout: float) -> dict[str, Any]:
        """One question to an OpenAI-style server; its whole answer."""
        near = on_this_mac(cfg)
        http = self._near if near or of_the_user(cfg) else self._far
        url = clean(cfg.base_url).rstrip("/")
        headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if (key := cfg.api_key()) else {})}
        limit = httpx.Timeout(timeout, connect=min(timeout, NEAR_S if near else FAR_S))
        if not near and of_the_user(cfg):
            res = await self._once.post(http, url, headers, question, limit)
        else:
            res = await http.post(f"{url}/chat/completions", headers=headers, json=question, timeout=limit)
        res.raise_for_status()
        return res.json()

    async def short(self, cfg: LLMConfig, messages: list[dict[str, Any]], most: int) -> str:
        """An answer of a few words, without thinking."""
        return words((await self.chat(cfg, payload(cfg, messages, most), 8.0))["choices"][0]["message"])

    async def proofread(self, text: str, before: str, known: list[str]) -> str:
        """Dictated words with the slips of the ear put right. Whatever goes wrong or takes long, they stay as they were heard.
        With a little thinking 15 of 20 slips and 0 of 28 good sentences changed; without it two were changed into something else."""
        cfg, asked, most = self.cfg, proofread.messages(text, before, known), 1500 + 2 * len(text)
        try:
            if cfg.claude:
                better = await claude.say(cfg.model, asked, most, proofread.PATIENCE_S)
            else:
                better = words((await self.chat(cfg, payload(cfg, asked, most, thinks="low"), proofread.PATIENCE_S))["choices"][0]["message"])
        except Exception as exc:
            print(f"[dictation] not proofread ({type(exc).__name__})", flush=True)
            return text
        return proofread.accepted(text, better)

    async def aclose(self) -> None:
        for http in {self._near, self._far}:
            await http.aclose()


class Once:
    """Away from home each step of a task would send all its pictures again, 340 KB each. Where `scripts/image_dedup_proxy.py` stands
    before the server, a picture goes there once and by its name from then on; the server gets the same bytes either way."""

    def __init__(self) -> None:
        self.session, self.there, self.sent = uuid.uuid4().hex, None, set()

    async def post(self, http: httpx.AsyncClient, url: str, headers: dict[str, str], question: dict[str, Any], limit: httpx.Timeout) -> httpx.Response:
        if self.there is None:
            try:
                res = await http.get(f"{url.removesuffix('/v1')}/_dedup_health", timeout=FAR_S)
                self.there = res.status_code == 200 and res.json().get("image_dedup") is True
            except ValueError:
                self.there = False
            print(f"[LLM] pictures go to {urlsplit(url).hostname} {'once each' if self.there else 'every time'}", flush=True)
        send = lambda body: http.post(f"{url}/chat/completions", headers={**headers, "X-SkyDive-Session-Id": self.session}, json=body, timeout=limit)  # noqa: E731
        if not self.there:
            return await send(question)
        named, new = self._named(question, self.sent)
        res = await send(named)
        if res.status_code == 409:  # it was started anew and knows none of them
            named, new = self._named(question, set())
            res = await send(named)
        if res.is_success:
            self.sent |= new
        return res

    @staticmethod
    def _named(question: dict[str, Any], known: set[str]) -> tuple[dict[str, Any], set[str]]:
        new: set[str] = set()

        def part(p: Any) -> Any:
            if not isinstance(p, dict) or p.get("type") != "image_url":
                return p
            url = p["image_url"]["url"]
            key = hashlib.sha256(url.encode()).hexdigest()[:24]
            if key in known:
                return {"type": "image_url", "image_url": {"url": f"cache://{key}"}}
            new.add(key)
            return {"type": "image_url", "image_url": {"url": url, "cache_key": key}}
        turns = [{**m, "content": [part(p) for p in m["content"]]} if isinstance(m.get("content"), list) else m for m in question["messages"]]
        return {**question, "messages": turns}, new
