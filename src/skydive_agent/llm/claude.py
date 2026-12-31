"""Claude as Ariel's brain, through Anthropic's own library."""
from __future__ import annotations

import asyncio
from typing import Any

_api: Any = None


class NotSignedIn(Exception):
    """There is neither a key nor a login."""


async def _key() -> str:
    """The key in the login keychain (docs/models.md says how to put it there), read when needed and kept nowhere else."""
    for item in (("ariel-anthropic",),):
        try:
            asked = await asyncio.create_subprocess_exec(
                "/usr/bin/security", "find-generic-password", "-s", *item, "-w", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            out, _ = await asyncio.wait_for(asked.communicate(), 5)
        except (OSError, asyncio.TimeoutError):
            continue
        if asked.returncode == 0 and (key := out.decode().strip()):
            return key
    return ""


async def ask(*, timeout: float = 30.0, **question: Any) -> Any:
    """One question, one whole answer."""
    import anthropic
    global _api
    if _api is None:
        key = await _key()  # without one: an `ant auth login`, which the library finds by itself
        _api = anthropic.AsyncAnthropic(max_retries=1, **({"api_key": key} if key else {}))
    try:
        return await _api.with_options(timeout=timeout).messages.create(**question)
    except (anthropic.AnthropicError, TypeError) as exc:
        if isinstance(exc, anthropic.AuthenticationError) or not isinstance(exc, anthropic.APIError):
            _api = None  # look again next time
        if not isinstance(exc, anthropic.APIError):  # the library says so in either way
            raise NotSignedIn(str(exc)) from exc
        raise


def text_of(reply: Any) -> str:
    return "".join(b.text for b in reply.content if b.type == "text").strip()


async def say(model: str, messages: list[dict[str, str]], most: int, timeout: float) -> str:
    """A question in words only, with a little thinking."""
    system = [{"type": "text", "text": m["content"], "cache_control": {"type": "ephemeral"}} for m in messages if m["role"] == "system"]
    turns = [{"role": m["role"], "content": [{"type": "text", "text": m["content"]}]} for m in messages if m["role"] != "system"]
    return text_of(await ask(timeout=timeout, model=model, messages=turns, max_tokens=max(4096, most), **({"system": system} if system else {}),
                             thinking={"type": "adaptive"}, output_config={"effort": "low"}))


def trouble(exc: Exception) -> str:
    """What the user is told when Claude cannot be reached. Silence would look like Ariel being stupid."""
    status, low = getattr(exc, "status_code", 0) or 0, str(exc).lower()
    if "credit balance" in low:
        return "Haiku 的 API 额度用完了。"
    if status in (401, 403) or isinstance(exc, NotSignedIn):
        return "Haiku 没有可用的密钥，怎么设置写在 docs/models.md 里。"
    if status == 429:
        return "Haiku 说我问得太快了，等一下再试。"
    return f"Haiku 没有回应（{status or '网络不通'}）。"
