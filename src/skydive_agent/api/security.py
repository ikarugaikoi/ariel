# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""Web pages stay outside.

The brain listens on 127.0.0.1 without a login, so every page open in the user's browser can reach it, and could send Ariel to
work, or have the screenshots and the key sent to a server of its own. Browsers say where a request comes from: such requests are
refused before anything is done, and so are those under a foreign name for this address (DNS rebinding). Programs on this Mac say
nothing of the kind and are not affected.
"""
from __future__ import annotations

import ipaddress
import json
import os
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit

_PORTS = {"http": 80, "https": 443}


def _listed(given: Iterable[str] | str, env: str) -> list[str]:
    given = given.split(",") if isinstance(given, str) else list(given or ())
    return [x.strip().lower() for x in (*given, *os.environ.get(env, "").split(",")) if x.strip()]


def _name(host: str) -> str:
    """The name in a Host header, without the port."""
    try:
        parts = urlsplit(f"//{host.strip().lower()}")
        _ = parts.port  # raises when it is none
        return (parts.hostname or "").rstrip(".")
    except ValueError:
        return ""


def _origin(value: str) -> tuple[str, str, int] | None:
    try:
        parts = urlsplit(value.strip().lower())
        port = parts.port or _PORTS.get(parts.scheme)
    except ValueError:
        return None
    return (parts.scheme, parts.hostname, port) if parts.scheme and parts.hostname and port else None


def is_this_mac(host: str) -> bool:
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _is_address(host: str) -> bool:
    try:
        return bool(ipaddress.ip_address(host.split("%", 1)[0]))
    except ValueError:
        return False


class LocalOriginGuard:
    """In front of every route, HTTP and WebSocket."""

    def __init__(self, app: Any, *, allowed_hosts: Iterable[str] | str = (), allowed_origins: Iterable[str] | str = ()):
        self.app = app
        self.hosts = {_name(h) for h in _listed(allowed_hosts, "SKYDIVE_ALLOWED_HOSTS")}
        self.origins = {o for x in _listed(allowed_origins, "SKYDIVE_ALLOWED_ORIGINS") if (o := _origin(x))}

    def check(self, scope: dict[str, Any]) -> str | None:
        """Why it is refused, or None."""
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in reversed(scope.get("headers") or [])}  # the first of each counts
        if (host := headers.get("host")) is not None and not ((name := _name(host)) == "localhost" or _is_address(name) or name in self.hosts):
            return f"untrusted Host header {host!r}"
        origin, site = headers.get("origin"), headers.get("sec-fetch-site", "").lower()
        if origin is not None and _origin(origin) not in self.origins:
            return f"a web page: {origin!r}"
        if origin is None and site not in ("", "none"):  # an <img> has no Origin, but the browser still says that it is a page's
            return f"a web page (Sec-Fetch-Site: {site})"
        return None

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket") or (why := self.check(scope)) is None:
            return await self.app(scope, receive, send)
        print(f"[SECURITY] refused {scope.get('path')}: {why}", flush=True)
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 1008})
        body = json.dumps({"error": "forbidden", "reason": why}).encode()
        await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
