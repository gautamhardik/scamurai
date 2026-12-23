"""FastAPI app: static UI + streaming investigation API.

On localhost it needs no sign-in. Anywhere else it needs access tokens (one per person, revocable), and each
person sees only their own reports. Same-origin only (no CORS), Host allow-list (DNS rebinding), cross-site writes
refused (CSRF), strict CSP, body limit enforced while reading, rate limit per visitor, and caps on running and
waiting checks.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from html import escape
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from starlette.requests import ClientDisconnect

from scamurai import __version__
from scamurai.config import PACKAGE_DIR, get_settings, startup_problem
from scamurai.errors import InputError, ScamuraiError
from scamurai.ingest.images import MAX_UPLOAD_BYTES, sniff
from scamurai.ingest.validate import validate_input
from scamurai.investigate.orchestrator import Investigator
from scamurai.logs import log_event, setup_logging
from scamurai.metrics import METRICS
from scamurai.store import SEARCH_SPEND, Store
from scamurai.web.limits import BodyLimit, RateLimiter, client_key

log = logging.getLogger("scamurai.web")
STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "scamurai_token"
TOO_LARGE = "That image is over 5 MB. Try a smaller screenshot."
BODY_TIMEOUT_S = 20.0  # to receive a whole request body
LOGIN_BODY_BYTES = 16 * 1024

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data: blob: https://serpapi.com https://*.gstatic.com https://*.googleusercontent.com; "
        "connect-src 'self'; font-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


DEMO_PRIVACY = ('<p class="hint"><b>This site is a demo on recorded examples.</b> It sends nothing to an AI service, SerpApi or '
                "Google, and saves nothing you paste. The rest of this page describes the full version.</p>")
DEMO_PRIVACY_HI = ('<p class="hint"><b>यह साइट रिकॉर्ड किए गए उदाहरणों का डेमो है।</b> यह आपका मैसेज किसी AI सेवा, SerpApi या Google को '
                   "नहीं भेजती और कुछ भी सेव नहीं करती। इस पेज की बाकी बातें पूरे संस्करण के लिए हैं।</p>")


def _err(exc: ScamuraiError) -> JSONResponse:
    return JSONResponse({"error": exc.as_dict()}, status_code=exc.status)


def _refuse(code: str, message: str, status: int, *, retryable: bool = False) -> JSONResponse:
    METRICS.inc("scamurai_rejected_total", reason=code)
    return _err(ScamuraiError(code, message, status=status, retryable=retryable))


def _hostname(value: str) -> str:
    """Host header without the port ("[::1]:8000" → "[::1]", "localhost:8000" → "localhost")."""
    value = value.strip().lower()
    if value.startswith("["):
        return value[: value.find("]") + 1]
    return value.split(":", 1)[0]


def allowed_hosts(host_setting: str, extra: str) -> set[str]:
    hosts = {"127.0.0.1", "localhost", "[::1]"}
    hosts |= {h.strip().lower() for h in extra.split(",") if h.strip()}
    if host_setting not in ("0.0.0.0", "::", ""):
        bare_ipv6 = host_setting.count(":") > 1 and not host_setting.startswith("[")
        hosts.add(_hostname(f"[{host_setting}]" if bare_ipv6 else host_setting))
    return hosts


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.scamurai_log_level)
    store = Store(settings.db_path)
    problem = startup_problem(settings, bool(store.token_list()))
    if problem:
        store.close()
        raise RuntimeError(problem)
    investigator = Investigator(settings, store)
    limiter = RateLimiter(settings.scamurai_rate_limit_per_10min, 600)
    login_limiter = RateLimiter(10, 600)
    slots = asyncio.Semaphore(settings.scamurai_max_concurrent_investigations)
    capacity = settings.scamurai_max_concurrent_investigations + settings.scamurai_max_queued_investigations
    admitted = 0  # checks running, waiting, or still uploading
    shared_token = settings.scamurai_access_token.get_secret_value().strip() if settings.scamurai_access_token else ""
    retention = settings.scamurai_report_retention_days
    hosts = allowed_hosts(settings.scamurai_host, settings.scamurai_allowed_hosts)
    ip_header = settings.scamurai_client_ip_header.strip().lower()
    scenarios = json.loads((PACKAGE_DIR / "demo" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]

    async def prune_hourly() -> None:
        while True:
            try:
                await asyncio.to_thread(store.prune, retention_days=retention)
            except Exception as exc:  # noqa: BLE001 — try again next hour
                log_event(log, "prune_failed", error=type(exc).__name__)
            await asyncio.sleep(3600)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if store.closed:  # the same app started a second time
            store.open()
        pruner = asyncio.create_task(prune_hourly())
        try:
            yield
        finally:
            pruner.cancel()
            with suppress(asyncio.CancelledError):
                await pruner
            store.close()

    app = FastAPI(title="Scamurai", version=__version__, docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)

    # ------------------------------------------------------------------ who is asking
    def sign_in_required() -> bool:
        return bool(shared_token) or bool(store.token_list())  # revoking every token must not open the server

    def find_user(token: str) -> dict[str, Any] | None:
        if not token:
            return None
        if shared_token and secrets.compare_digest(token.encode("utf-8"), shared_token.encode("utf-8")):
            return {"id": "shared", "daily_checks": None}
        return store.token_find(token)

    def token_of(request: Request) -> str:
        bearer = request.headers.get("authorization", "")
        return (request.headers.get("x-scamurai-token")
                or (bearer[7:].strip() if bearer[:7].lower() == "bearer " else "")
                or request.cookies.get(COOKIE) or "")

    def visitor_of(request: Request) -> str:
        named = request.headers.get(ip_header, "").split(",")[0].strip() if ip_header else ""
        return client_key(named or (request.client.host if request.client else None))

    def too_many_attempts() -> Response:
        return _refuse("rate_limited", "Too many attempts. Please wait a few minutes.", 429, retryable=True)

    def release_slot() -> None:
        nonlocal admitted
        admitted -= 1

    async def guard(request: Request) -> Response | None:
        """The reason to refuse this request, if any. Runs before the body is read."""
        nonlocal admitted
        path = request.scope["path"]
        if path == "/healthz":  # load balancers call it by IP address and without credentials
            return None
        # DNS rebinding: a page on evil.example that re-resolves to 127.0.0.1 still sends its own Host.
        host = request.headers.get("host", "")
        if _hostname(host) not in hosts:
            return _refuse("bad_host", "Unknown host.", 400)
        # CSRF: another site can't make the browser start (and pay for) checks or delete reports here.
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("origin")
            try:
                foreign = origin is not None and urlsplit(origin).netloc.lower() != host.lower()
            except ValueError:  # e.g. "http://["
                foreign = True
            if foreign or request.headers.get("sec-fetch-site") == "cross-site":
                return _refuse("cross_site", "Cross-site requests are not allowed.", 403)
        visitor = visitor_of(request)
        if path == "/metrics" and settings.scamurai_public_demo:
            return _refuse("not_found", "Not found.", 404)
        if path == "/api/login":
            return too_many_attempts() if login_limiter.blocked(visitor) else None
        request.state.owner, request.state.daily = "local", 0
        if path.startswith("/api/") or path == "/metrics":
            if sign_in_required():
                token = token_of(request)
                if token and login_limiter.blocked(visitor):  # wrong tokens in a header count like wrong sign-ins
                    return too_many_attempts()
                user = find_user(token)
                if user is None:
                    if token:
                        login_limiter.allow(visitor)
                    return _refuse("unauthorized", "Please sign in with your access token.", 401)
                daily = user["daily_checks"]
                request.state.owner = user["id"]
                request.state.daily = settings.scamurai_checks_per_user_per_day if daily is None else daily
        if path == "/api/investigations" and request.method == "POST":
            if admitted >= capacity:
                return _refuse("busy", "Scamurai is very busy right now. Please try again in a minute.", 503,
                               retryable=True)
            owner = request.state.owner
            if not limiter.allow(visitor if owner in ("local", "shared") else f"user:{owner}"):
                return _refuse("rate_limited", "Too many checks in a short time. Please wait a few minutes.", 429,
                               retryable=True)
            # Taken before the body is read, so held-back uploads can't all pass. BodyLimit gives it back.
            admitted += 1
            request.scope["scamurai.release"] = release_slot
        return None

    @app.middleware("http")
    async def security(request: Request, call_next):  # type: ignore[no-untyped-def]
        try:
            response: Response = await guard(request) or await call_next(request)
        except ClientDisconnect:
            response = Response(status_code=400)
        except Exception:  # noqa: BLE001 — an error page still carries the security headers
            log.exception("request failed")
            response = _err(ScamuraiError("internal", "Something went wrong on our side. Please try again.",
                                          status=500, retryable=True))
        for name, value in HEADERS.items():
            response.headers[name] = value
        if request.scope["scheme"] == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.scope["path"].startswith("/static/"):
            response.headers.setdefault("Cache-Control", "no-cache")  # revalidate, so UI updates show up
        elif request.scope["path"].startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.add_middleware(BodyLimit, max_bytes=MAX_UPLOAD_BYTES + 256 * 1024, message=TOO_LARGE,  # outermost
                       path_limits={"/api/login": LOGIN_BODY_BYTES}, timeout_s=BODY_TIMEOUT_S, headers=HEADERS)

    # ------------------------------------------------------------------ pages
    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/privacy", include_in_schema=False)
    async def privacy() -> HTMLResponse:
        who = " · ".join(escape(x) for x in (settings.scamurai_operator, settings.scamurai_operator_contact) if x)
        page = (STATIC / "privacy.html").read_text(encoding="utf-8")
        page = page.replace("{{operator}}", who or "not stated by the operator").replace(
            "{{operator_hi}}", who or "संचालक ने नहीं बताया").replace(
            "{{demo}}", DEMO_PRIVACY if settings.scamurai_public_demo else "").replace(
            "{{demo_hi}}", DEMO_PRIVACY_HI if settings.scamurai_public_demo else "")
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    # ------------------------------------------------------------------ operations
    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> JSONResponse:
        """For load balancers: is this process up, and can it use its database? Says nothing else."""
        try:
            store.ping()
        except Exception:  # noqa: BLE001
            return JSONResponse({"status": "error"}, 503)
        return JSONResponse({"status": "ok"})

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> PlainTextResponse:
        return PlainTextResponse(METRICS.render(), media_type="text/plain; version=0.0.4")

    # ------------------------------------------------------------------ session
    @app.post("/api/login")
    async def login(request: Request, token: str = Form("", max_length=200)) -> Response:
        visitor = visitor_of(request)
        if login_limiter.blocked(visitor):  # again: many may have passed the guard while still uploading
            return too_many_attempts()
        if find_user(token.strip()) is None:
            login_limiter.allow(visitor)
            return _refuse("unauthorized", "That access token isn't valid.", 401)
        response = JSONResponse({"status": "ok"})
        response.set_cookie(COOKIE, token.strip(), httponly=True, samesite="strict", max_age=30 * 86400,
                            secure=request.url.scheme == "https")
        return response

    @app.post("/api/logout")
    async def logout() -> JSONResponse:
        response = JSONResponse({"status": "ok"})
        response.delete_cookie(COOKIE, httponly=True, samesite="strict")
        return response

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        credits = await investigator.serp.credits_left() if settings.scamurai_mode == "live" else None
        return {
            "status": "ok",
            "version": __version__,
            "mode": settings.scamurai_mode,
            "public_demo": settings.scamurai_public_demo,
            "signed_in": sign_in_required(),
            "stores_reports": settings.scamurai_store_reports,
            "retention_days": retention,
            "serpapi": {"configured": settings.serpapi_configured, "credits_left": credits},
            "llm": {"configured": settings.llm_configured},
            "today": store.usage_get(),
        }

    @app.get("/api/examples")
    async def examples() -> list[dict[str, Any]]:
        return [
            {
                "id": s["id"], "title": s["title"], "kind": s["kind"], "text": s.get("text"),
                "image": f"/static/examples/{s['image']}" if s.get("image") else None,
                "image_url": s.get("image_url"),
            }
            for s in scenarios if s["id"] != "electricity_injection"
        ]

    # ------------------------------------------------------------------ reports
    not_found = {"error": {"code": "not_found", "message": "Report not found or expired.", "retryable": False}}

    @app.get("/api/investigations/{investigation_id}")
    async def get_report(request: Request, investigation_id: str) -> JSONResponse:
        report = store.get_report(investigation_id[:64], owner=request.state.owner, retention_days=retention)
        return JSONResponse(report) if report else JSONResponse(not_found, 404)

    @app.delete("/api/investigations/{investigation_id}")
    async def delete_report(request: Request, investigation_id: str) -> JSONResponse:
        deleted = store.delete_report(investigation_id[:64], owner=request.state.owner)
        return JSONResponse({"deleted": 1}) if deleted else JSONResponse(not_found, 404)

    @app.delete("/api/investigations")
    async def delete_all_reports(request: Request) -> Response:
        if request.state.owner == "shared":  # one person must not erase what others with the same token saved
            return _refuse("forbidden", "This access token is shared, so reports can only be deleted one by one.", 403)
        return JSONResponse({"deleted": store.delete_all(owner=request.state.owner)})

    @app.post("/api/investigations/{investigation_id}/feedback")
    async def feedback(request: Request, investigation_id: str, vote: Literal["right", "wrong"] = Form()) -> JSONResponse:
        if not store.save_feedback(investigation_id[:64], vote, owner=request.state.owner):
            return JSONResponse(not_found, 404)
        METRICS.inc("scamurai_feedback_total", vote=vote)
        return JSONResponse({"status": "ok"})

    # ------------------------------------------------------------------ checks
    @app.post("/api/investigations")
    async def investigate(
        request: Request,
        text: str | None = Form(None),
        url: str | None = Form(None),
        phone: str | None = Form(None),
        image_url: str | None = Form(None),
        lang: str = Form("auto"),
        example_id: str | None = Form(None),
        image: UploadFile | None = File(None),
    ) -> Response:
        image_bytes: bytes | None = None
        if image is not None and image.filename:
            image_bytes = await image.read(MAX_UPLOAD_BYTES + 1)
            if len(image_bytes) > MAX_UPLOAD_BYTES:
                return _err(InputError("image_too_large", TOO_LARGE, status=413))
            if not image_bytes:
                image_bytes = None
            elif sniff(image_bytes) is None:
                return _err(InputError("invalid_image", "Scamurai can read PNG, JPG or WebP screenshots only.", status=415))
        try:
            inp = validate_input(text=text, image=image_bytes, image_url=image_url, url=url, phone=phone,
                                 lang=lang, example_id=example_id)
        except ScamuraiError as exc:
            return _err(exc)
        owner = request.state.owner
        day = store.usage_day()
        if owner != "local" and not store.user_reserve(owner, request.state.daily):
            return _refuse("daily_limit", "You've used all your checks for today. They reset at 05:30 IST.", 429)

        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def emit(event: dict[str, Any]) -> None:
            await queue.put(event)

        async def run_check() -> None:
            if slots.locked():
                await emit({"type": "queued"})
            METRICS.inc("scamurai_queued")
            try:
                await slots.acquire()
            finally:
                METRICS.inc("scamurai_queued", -1)
            METRICS.inc("scamurai_running")
            try:
                report, _ = await investigator.run(inp, emit, owner=owner)
                METRICS.inc("scamurai_checks_total", level=report.level)
                METRICS.inc("scamurai_check_seconds_sum", report.stats.latency_ms / 1000)
                await emit({"type": "report", "report": report.model_dump(mode="json")})
            finally:
                METRICS.inc("scamurai_running", -1)
                slots.release()

        def refund(spend: list[int]) -> None:
            if owner != "local" and spend[0] <= 0:  # nothing billed for this check
                store.user_release(owner, day)

        async def runner() -> None:
            spend = [0]
            SEARCH_SPEND.set(spend)  # this task's context; the searches it starts share the same list
            try:
                await run_check()
            except ScamuraiError as exc:
                refund(spend)
                METRICS.inc("scamurai_check_errors_total", code=exc.code)
                await emit({"type": "error", **exc.as_dict()})
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                refund(spend)
                METRICS.inc("scamurai_check_errors_total", code="internal")
                log.exception("investigation crashed")
                await emit({"type": "error", "code": "internal",
                            "message": "Something went wrong on our side. Please try again.", "retryable": True})
            finally:
                queue.put_nowait(None)

        async def stream() -> AsyncIterator[bytes]:
            task = asyncio.create_task(runner())  # started here, so a visitor who has already left starts nothing
            try:
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=10)
                    except TimeoutError:
                        yield b'{"type":"ping"}\n'
                        continue
                    if event is None:
                        break
                    yield (json.dumps(event, ensure_ascii=False, default=str) + "\n").encode("utf-8")
            finally:
                task.cancel()

        return StreamingResponse(stream(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return app
