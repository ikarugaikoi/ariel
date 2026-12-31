#!/usr/bin/env python3
# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""At home, in front of the Qwen, for the Ariel on the laptop: each screenshot comes over the net once, and by its name after that.

A step sends the whole talk again with all its pictures, 340 KB each. The client (llm/client.py, `Once`) sends a new one with a
`cache_key`, and later `cache://<key>` in its place; here the very same bytes are put back in, so the Qwen notices nothing and
finds its cache. A name that is not known (started anew, or too long ago) is answered with 409, and the client sends them again.

Only questions go through, nothing else of the server behind. It has no login of its own: let nobody but your own tailnet reach it.
"""
from __future__ import annotations

import argparse
import asyncio
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from typing import Any

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

PICTURES = 512          # kept for each connection
FORGOTTEN_S = 2 * 3600  # a connection that has asked nothing for so long


class Pictures:
    """What each connection has sent, the oldest first."""

    def __init__(self) -> None:
        self._of: dict[str, tuple[float, OrderedDict[str, str]]] = {}

    def put_back(self, connection: str, question: dict[str, Any]) -> list[str]:
        """The question as it was meant. Returns the names that nobody knows."""
        now = time.monotonic()
        self._of = {c: (at, kept) for c, (at, kept) in self._of.items() if now - at < FORGOTTEN_S}
        kept, unknown = self._of.get(connection, (now, OrderedDict()))[1], []
        self._of[connection] = now, kept
        for turn in question.get("messages") or ():
            for part in turn.get("content") if isinstance(turn.get("content"), list) else ():
                if part.get("type") != "image_url":
                    continue
                picture = part["image_url"]
                key, url = picture.pop("cache_key", None), picture["url"]
                if key:
                    kept[key] = url
                elif url.startswith("cache://"):
                    if (known := kept.get(url[8:])) is None:
                        unknown.append(url[8:])
                    else:
                        picture["url"] = known
                        kept.move_to_end(url[8:])
        while len(kept) > PICTURES:
            kept.popitem(last=False)
        return unknown


def create_app(upstream: str, http: httpx.AsyncClient | None = None) -> Starlette:
    pictures, http = Pictures(), http or httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0), trust_env=False)

    async def health(_req: Request) -> JSONResponse:
        return JSONResponse({"image_dedup": True})

    async def ask(req: Request) -> Response:
        try:
            question = await req.json()
            unknown = pictures.put_back(req.headers.get("x-skydive-session-id", ""), question)
        except (ValueError, TypeError, KeyError, AttributeError):
            return JSONResponse({"error": "not a question"}, status_code=400)
        if unknown:
            return JSONResponse({"error": "unknown pictures", "missing_keys": unknown}, status_code=409)
        headers = {"authorization": auth} if (auth := req.headers.get("authorization")) else {}
        # Ariel thinks ahead and gives most of it up again: the model must not go on with what nobody waits for any more.
        answer = asyncio.create_task(http.post(f"{upstream.rstrip('/')}/v1/chat/completions", headers=headers, json=question))
        gone = asyncio.create_task(req.receive())
        try:
            await asyncio.wait({answer, gone}, return_when=asyncio.FIRST_COMPLETED)
            if not answer.done():
                answer.cancel()
                return Response(status_code=499)
            res = answer.result()
        except httpx.HTTPError as exc:
            return JSONResponse({"error": f"the model does not answer: {type(exc).__name__}"}, status_code=502)
        finally:
            gone.cancel()
        return Response(res.content, res.status_code, media_type=res.headers.get("content-type", "application/json"))

    @asynccontextmanager
    async def life(_app: Starlette):
        yield
        await http.aclose()
    return Starlette(routes=[Route("/_dedup_health", health), Route("/v1/chat/completions", ask, methods=["POST"])], lifespan=life)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8002)
    ap.add_argument("--upstream", default="http://127.0.0.1:8000")
    a = ap.parse_args()
    uvicorn.run(create_app(a.upstream), host=a.host, port=a.port, log_level="warning")
