"""Request limits that must hold before a body is parsed."""

from __future__ import annotations

import ipaddress
import json
import time
from collections import deque
from typing import Any


class RateLimiter:
    """At most `limit` hits per key in a sliding window. Keys with no recent hits are forgotten."""

    def __init__(self, limit: int, window_s: float) -> None:
        self.limit, self.window = limit, window_s
        self.hits: dict[str, deque[float]] = {}
        self._swept = time.monotonic()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        if now - self._swept > self.window:
            self._swept = now
            self.hits = {k: q for k, q in self.hits.items() if q and now - q[-1] <= self.window}
        q = self.hits.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


def client_key(host: str | None) -> str:
    """One key per visitor. A home or phone connection owns a whole IPv6 /64, so that counts as one."""
    try:
        ip = ipaddress.ip_address(host or "")
    except ValueError:
        return host or "local"
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False).network_address) + "/64"
    return str(ip)


class BodyLimit:
    """Stops reading a request once it passes the limit, whether or not it declared its size.

    A chunked upload has no Content-Length, so checking the header alone lets any amount of data reach the
    multipart parser, which writes it to disk.
    """

    def __init__(self, app: Any, max_bytes: int, message: str) -> None:
        self.app, self.max_bytes = app, max_bytes
        self.body = json.dumps({"error": {"code": "image_too_large", "message": message, "retryable": False}}).encode()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            return await self._refuse(send)
        seen, over, started = 0, False, False

        async def limited_receive() -> dict[str, Any]:
            nonlocal seen, over
            if over:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.max_bytes:
                    over = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: dict[str, Any]) -> None:
            nonlocal started
            if over and not started:
                return  # the app's own answer to a cut-off body; ours follows
            started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not over or started:
                raise
        if over and not started:
            await self._refuse(send)

    async def _refuse(self, send: Any) -> None:
        await send({"type": "http.response.start", "status": 413, "headers": [
            (b"content-type", b"application/json"), (b"content-length", str(len(self.body)).encode()),
            (b"connection", b"close"), (b"x-content-type-options", b"nosniff")]})
        await send({"type": "http.response.body", "body": self.body})
