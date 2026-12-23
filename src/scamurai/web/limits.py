"""Request limits that must hold before a body is parsed."""

from __future__ import annotations

import asyncio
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

    def blocked(self, key: str) -> bool:
        """Whether this key has used up its window, without counting a hit."""
        now = time.monotonic()
        return sum(now - t <= self.window for t in self.hits.get(key, ())) >= self.limit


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
    """Stops reading a request once it passes the size or time limit, whether or not it declared its size.

    A chunked upload has no Content-Length, so checking the header alone lets any amount of data reach the
    multipart parser, which writes it to disk. A body sent very slowly would hold its connection for ever.
    It also runs `scope["scamurai.release"]`, if set, once the request is over however it ended.
    """

    def __init__(self, app: Any, max_bytes: int, message: str, *, path_limits: dict[str, int] | None = None,
                 timeout_s: float = 20, headers: dict[str, str] | None = None) -> None:
        self.app, self.max_bytes, self.timeout_s = app, max_bytes, timeout_s
        self.path_limits = path_limits or {}
        self.headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
        self.too_large = (413, self._error("image_too_large", message, False))
        self.small_too_large = (413, self._error("too_large", "That request is too large.", False))
        self.too_slow = (408, self._error("timeout", "The upload took too long. Please try again.", True))

    @staticmethod
    def _error(code: str, message: str, retryable: bool) -> bytes:
        return json.dumps({"error": {"code": code, "message": message, "retryable": retryable}}).encode()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit, too_large = self.max_bytes, self.too_large
        if scope["path"] in self.path_limits:
            limit, too_large = self.path_limits[scope["path"]], self.small_too_large
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            return await self._refuse(send, too_large)
        seen, started, complete = 0, False, False
        refusal: tuple[int, bytes] | None = None
        deadline = time.monotonic() + self.timeout_s

        async def limited_receive() -> dict[str, Any]:
            nonlocal seen, refusal, complete
            if refusal:
                return {"type": "http.disconnect"}
            if complete:  # from here on it only waits for the visitor to leave
                return await receive()
            try:
                message = await asyncio.wait_for(receive(), max(0.0, deadline - time.monotonic()))
            except TimeoutError:
                refusal = self.too_slow
                return {"type": "http.disconnect"}
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                complete = not message.get("more_body", False)
                if seen > limit:
                    refusal = too_large
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: dict[str, Any]) -> None:
            nonlocal started
            if refusal and not started:
                return  # the app's own answer to a cut-off body; ours follows
            started = True
            await send(message)

        try:
            try:
                await self.app(scope, limited_receive, guarded_send)
            except Exception:
                if not refusal or started:
                    raise
            if refusal and not started:
                await self._refuse(send, refusal)
        finally:
            release = scope.pop("scamurai.release", None)
            if release is not None:
                release()

    async def _refuse(self, send: Any, refusal: tuple[int, bytes]) -> None:
        status, body = refusal
        await send({"type": "http.response.start", "status": status, "headers": [
            (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"), *self.headers]})
        await send({"type": "http.response.body", "body": body})
