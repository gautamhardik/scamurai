"""Server behaviour under abuse, cancellation and sign-in."""

import asyncio
import io
import json
import logging
import socket
import struct
import threading
import time
import zlib

import pytest
import uvicorn
from fastapi.testclient import TestClient
from PIL import Image

from scamurai.config import Settings, get_settings
from scamurai.errors import InputError
from scamurai.ingest.images import prepare_image
from scamurai.ingest.redact import redact_pii
from scamurai.ingest.validate import validate_input
from scamurai.investigate.orchestrator import Investigator
from scamurai.llm import client as llm_client
from scamurai.logs import _JsonFormatter
from scamurai.metrics import METRICS
from scamurai.serp import client as serp_client
from scamurai.serp.client import Budget, SerpClient
from scamurai.store import Store
from scamurai.web.limits import RateLimiter, client_key

NO_RESULTS = {"error": "Google hasn't returned any results for this query."}
BASE = "http://127.0.0.1:8000"
TEXT = {"text": "Hello, please call 98311 22334 regarding your parcel."}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for key, value in {"SCAMURAI_MODE": "replay", "SCAMURAI_DATA_DIR": str(tmp_path), "SERPAPI_API_KEY": "",
                       "OPENROUTER_API_KEY": "", "SCAMURAI_RATE_LIMIT_PER_10MIN": "100"}.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


@pytest.fixture
def live(env):
    env.setenv("SCAMURAI_MODE", "live")
    env.setenv("SERPAPI_API_KEY", "test-key")

    async def no_credits(self, max_age_s=600):
        return None

    env.setattr(SerpClient, "credits_left", no_credits)
    return Settings(_env_file=None)


def app():
    from scamurai.web.app import create_app

    return create_app()


def store_of(env_settings=None) -> Store:
    return Store((env_settings or Settings(_env_file=None)).db_path)


def last_event(response) -> dict:
    return json.loads(response.text.strip().splitlines()[-1])


# ------------------------------------------------------------------ uploads
def _chunked_upload(port: int, megabytes: int) -> tuple[int, bytes]:
    """Send a body with no declared size; returns (MB the server took, status line)."""
    s = socket.create_connection(("127.0.0.1", port), timeout=20)
    s.sendall(f"POST /api/investigations HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nTransfer-Encoding: chunked\r\n"
              "Content-Type: multipart/form-data; boundary=X\r\n\r\n".encode())

    def chunk(b: bytes) -> None:
        s.sendall(f"{len(b):x}\r\n".encode() + b + b"\r\n")

    sent = 0
    try:
        chunk(b'--X\r\nContent-Disposition: form-data; name="image"; filename="a.jpg"\r\n'
              b"Content-Type: image/jpeg\r\n\r\n\xff\xd8\xff")
        for _ in range(megabytes):
            chunk(b"0" * (1 << 20))
            sent += 1
        chunk(b"\r\n--X--\r\n")
        s.sendall(b"0\r\n\r\n")
    except OSError:
        pass
    try:
        return sent, s.recv(100).split(b"\r\n")[0]
    except OSError:
        return sent, b""
    finally:
        s.close()


def test_undeclared_upload_size_is_cut_off(env):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app(), host="127.0.0.1", port=port, log_level="critical"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    try:
        sent, status = _chunked_upload(port, 200)
        assert sent < 60, "the server kept reading"  # what's beyond 5 MB is only socket buffering
        assert status in (b"", b"HTTP/1.1 413 Request Entity Too Large", b"HTTP/1.1 413 Content Too Large")
        sent, status = _chunked_upload(port, 7)
        assert b" 413 " in status or status == b""
        assert _chunked_upload(port, 1)[1].split()[1] == b"200"  # a normal chunked upload still works
    finally:
        server.should_exit = True
        thread.join(10)


def test_png_metadata_cannot_burn_cpu():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buf, "PNG")
    data, exif = buf.getvalue(), b"Exif\0\0" * 600_000
    chunk = struct.pack(">I", len(exif)) + b"eXIf" + exif + struct.pack(">I", zlib.crc32(b"eXIf" + exif))
    started = time.perf_counter()
    with pytest.raises(InputError):  # malformed metadata is an input error, not a crash
        prepare_image(data[:33] + chunk + data[33:])
    assert time.perf_counter() - started < 2


# ------------------------------------------------------------------ sign-in
def test_each_user_sees_only_their_own_reports(env):
    store = store_of()
    (a_id, a), (_, b) = store.token_create("Asha"), store.token_create("Bilal")
    with TestClient(app(), base_url=BASE) as c:
        assert c.get("/api/health").status_code == 401
        headers = {"Authorization": f"Bearer {a}"}
        report = last_event(c.post("/api/investigations", data=TEXT, headers=headers))["report"]
        url = f"/api/investigations/{report['id']}"
        assert len(report["id"]) == 32
        assert c.get(url, headers=headers).status_code == 200
        other = {"Authorization": f"Bearer {b}"}
        assert c.get(url, headers=other).status_code == 404
        assert c.delete(url, headers=other).status_code == 404
        store.token_revoke(a_id)
        assert c.get(url, headers=headers).status_code == 401


def test_revoking_every_token_does_not_open_the_server(env):
    store = store_of()
    token_id, _ = store.token_create("Asha")
    store.token_revoke(token_id)
    with TestClient(app(), base_url=BASE) as c:
        assert c.get("/api/health").status_code == 401


def test_sign_in_sets_a_safe_cookie(env):
    _, token = store_of().token_create("Asha")
    with TestClient(app(), base_url="https://localhost") as c:
        assert c.post("/api/login", data={"token": "wrong"}).status_code == 401
        cookie = c.post("/api/login", data={"token": token}).headers["set-cookie"]
        assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
        r = c.get("/api/health")
        assert r.status_code == 200 and "max-age" in r.headers["strict-transport-security"]
        c.post("/api/logout")
        assert c.get("/api/health").status_code == 401


def test_token_in_the_address_is_not_accepted(env):
    env.setenv("SCAMURAI_ACCESS_TOKEN", "correct-horse-battery")
    with TestClient(app(), base_url=BASE) as c:
        assert "set-cookie" not in c.get("/?token=correct-horse-battery").headers
        assert c.get("/api/health", headers={"X-Scamurai-Token": "correct-horse-battery"}).status_code == 200


def test_odd_tokens_are_refused_not_crashed_on(env):
    env.setenv("SCAMURAI_ACCESS_TOKEN", "correct-horse-battery")
    with TestClient(app(), base_url=BASE, raise_server_exceptions=False) as c:
        r = c.get("/api/health", headers={"X-Scamurai-Token": b"\xe9"})
        assert r.status_code == 401 and "content-security-policy" in r.headers


def test_sign_in_attempts_are_limited(env):
    store_of().token_create("Asha")
    with TestClient(app(), base_url=BASE) as c:
        assert [c.post("/api/login", data={"token": "x"}).status_code for _ in range(12)][-1] == 429


def test_daily_limit_per_user(env):
    _, token = store_of().token_create("Asha", daily_checks=2)
    with TestClient(app(), base_url=BASE, headers={"Authorization": f"Bearer {token}"}) as c:
        codes = [c.post("/api/investigations", data=TEXT).status_code for _ in range(3)]
        assert codes == [200, 200, 429]


# ------------------------------------------------------------------ deleting and feedback
def test_delete_erases_the_report_and_its_reading(env):
    env.setenv("SCAMURAI_MODE", "replay")
    with TestClient(app(), base_url=BASE) as c:
        report = last_event(c.post("/api/investigations", data=TEXT))["report"]
        url = f"/api/investigations/{report['id']}"
        store = store_of()
        store.llm_put("k", "m", "v", {"data": {"address": "14 MG Road"}})
        store._conn.execute("UPDATE investigations SET llm_key = 'k'")
        assert c.post(f"{url}/feedback", data={"vote": "wrong"}).status_code == 200
        assert c.post(f"{url}/feedback", data={"vote": "maybe"}).status_code == 422
        assert store.feedback_rows()[0]["vote"] == "wrong"
        assert c.delete(url).json() == {"deleted": 1}
        assert c.get(url).status_code == 404
        for table in ("investigations", "llm_cache", "feedback"):
            assert store._conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        c.post("/api/investigations", data=TEXT)
        assert c.delete("/api/investigations").json() == {"deleted": 1}


def test_expired_reports_are_not_served_before_the_next_prune(env):
    store = store_of()
    store.save_investigation({"id": "a" * 32}, {"x": 1})
    store._conn.execute("UPDATE investigations SET created_at = created_at - 8 * 86400")
    assert store.get_report("a" * 32) is None


def test_older_database_is_upgraded(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite3"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE investigations (id TEXT PRIMARY KEY, created_at INTEGER NOT NULL, input_kinds TEXT NOT NULL,"
                " scam_type TEXT, level TEXT, score INTEGER, confidence TEXT, searches INTEGER, cache_hits INTEGER,"
                " latency_ms INTEGER, errors TEXT, report BLOB)")
    old.commit()
    old.close()
    store = Store(path)
    store.save_investigation({"id": "b"}, {"x": 1})
    assert store.get_report("b") == {"x": 1}


def test_backup_is_a_usable_copy(env, tmp_path):
    store = store_of()
    store.save_investigation({"id": "b"}, {"x": 1})
    store.backup(tmp_path / "copy.sqlite3")
    assert Store(tmp_path / "copy.sqlite3").get_report("b") == {"x": 1}


# ------------------------------------------------------------------ operations
def test_health_probe_needs_no_token_or_known_host(env):
    env.setenv("SCAMURAI_ACCESS_TOKEN", "correct-horse-battery")
    with TestClient(app(), base_url="http://10.1.2.3") as c:
        assert c.get("/healthz").json() == {"status": "ok"}
        assert c.get("/metrics").status_code == 400


def test_metrics_count_checks_without_content(env):
    before = METRICS.get("scamurai_checks_total", level="UNVERIFIED")
    with TestClient(app(), base_url=BASE) as c:
        c.post("/api/investigations", data=TEXT)
        body = c.get("/metrics").text
    assert METRICS.get("scamurai_checks_total", level="UNVERIFIED") == before + 1
    assert "scamurai_running 0" in body and "98311" not in body


def test_full_queue_is_refused(env):
    env.setenv("SCAMURAI_MAX_QUEUED_INVESTIGATIONS", "0")
    env.setenv("SCAMURAI_MAX_CONCURRENT_INVESTIGATIONS", "0")
    with TestClient(app(), base_url=BASE) as c:
        r = c.post("/api/investigations", data=TEXT)
        assert r.status_code == 503 and r.json()["error"]["retryable"]


def test_rate_limiter_forgets_old_visitors():
    limiter = RateLimiter(6, 0.02)
    for i in range(5000):
        limiter.allow(str(i))
    time.sleep(0.05)
    limiter.allow("x")
    assert len(limiter.hits) == 1


def test_one_ipv6_network_is_one_visitor():
    assert client_key("2001:db8::1") == client_key("2001:db8::ffff:2") != client_key("2001:db8:0:1::1")
    assert client_key("::ffff:203.0.113.9") == client_key("203.0.113.9")


def test_serve_logs_at_info(env):
    app()
    assert logging.getLogger("scamurai.investigate").isEnabledFor(logging.INFO)


def test_crash_logs_do_not_quote_the_message():
    pasted = "my OTP is " + str(482912 + 1)
    try:
        raise ValueError(f"could not parse {pasted}")
    except ValueError:
        import sys

        record = logging.LogRecord("x", logging.ERROR, "f", 1, "crashed", None, sys.exc_info())
    line = _JsonFormatter().format(record)
    assert "ValueError" in line and "482913" not in line


# ------------------------------------------------------------------ searches: cancelling, sharing, limits
async def test_cancelled_check_stops_searching(live, monkeypatch):
    started = []

    def call(self, request, timeout):
        started.append(request["q"])
        time.sleep(0.3)
        return NO_RESULTS

    async def slow_read(self, **kw):
        await asyncio.sleep(30)

    monkeypatch.setattr(SerpClient, "_call", call)
    monkeypatch.setattr(llm_client.LLMClient, "complete_json", slow_read)
    live.scamurai_serp_concurrency = 1
    before = asyncio.all_tasks()
    task = asyncio.create_task(Investigator(live, store_of(live)).run(
        validate_input(text="Pay at win-prize.top or call 98311 55555 or 98311 66666 now")))
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert asyncio.all_tasks() == before
    await asyncio.sleep(0.7)
    assert len(started) == 1  # the one already sent; the two still waiting were never sent


async def test_one_checks_timeout_does_not_kill_anothers(live, monkeypatch):
    calls = []

    def call(self, request, timeout):
        calls.append(request)
        time.sleep(1.6)
        return NO_RESULTS

    monkeypatch.setattr(SerpClient, "_call", call)
    live.scamurai_search_phase_budget_s = 1.1
    inv = Investigator(live, store_of(live))

    async def go(delay):
        await asyncio.sleep(delay)
        report, _ = await inv.run(validate_input(text="Electricity will be disconnected tonight"))
        return report.checks[0].status

    assert await asyncio.gather(go(0), go(0.8)) == ["failed", "no_results"]
    assert len(calls) == 1  # still one request between them


async def test_anothers_exhausted_budget_is_not_shared(live, monkeypatch):
    monkeypatch.setattr(SerpClient, "_call", lambda self, r, t: NO_RESULTS)
    client = SerpClient(live, store_of(live))
    params = {"q": "x"}
    a, b = await asyncio.gather(client.search("google", params, Budget(max_searches=0)),
                                client.search("google", params, Budget(max_searches=5)))
    assert (a.status, b.status) == ("skipped_budget", "no_results")


async def test_daily_cap_holds_for_parallel_searches(live, monkeypatch):
    calls = []
    monkeypatch.setattr(SerpClient, "_call", lambda self, r, t: calls.append(r) or time.sleep(0.05) or NO_RESULTS)
    live.scamurai_daily_search_cap = 3
    client = SerpClient(live, store_of(live))
    await asyncio.gather(*(client.search("google", {"q": str(i)}, Budget(max_searches=5)) for i in range(10)))
    assert len(calls) == 3


async def test_failed_credit_lookup_is_not_repeated_and_keeps_the_reserve(env, monkeypatch):
    env.setenv("SCAMURAI_MODE", "live")
    env.setenv("SERPAPI_API_KEY", "test-key")
    calls = []

    class Down:
        status_code = 503

    async def get(self, *a, **k):
        calls.append(a)
        return Down()

    monkeypatch.setattr(serp_client.httpx.AsyncClient, "get", get)
    client = SerpClient(Settings(_env_file=None), store_of())
    assert await asyncio.gather(*(client.credits_left() for _ in range(20))) == [None] * 20
    assert len(calls) == 1
    client._credits = (0.0, 4)  # last known balance, below the reserve of 10
    outcome = await client.search("google", {"q": "x"}, Budget(max_searches=5))
    assert outcome.status == "skipped_quota"


# ------------------------------------------------------------------ privacy
@pytest.mark.parametrize("text,secret", [
    ("482913 is your OTP for txn of Rs 5,000. Do not share.", "482913"), ("Your OTP is 482913", "482913"),
    ("482913 is the One Time Password for HDFC card", "482913"), ("482913 आपका ओटीपी है", "482913"),
    ("CVV 123, ATM PIN 4821", "123"), ("CVV 123, ATM PIN 4821", "4821"), ("Password: Hunter2!", "Hunter2"),
    ("My password is hunter22", "hunter22"), ("PAN abcde1234f", "abcde1234f"),
    ("A/c 50100234567890 IFSC HDFC0001234", "50100234567890"),
])
def test_secrets_are_removed(text, secret):
    assert secret not in redact_pii(text)[0]


@pytest.mark.parametrize("text", [
    "Never share your OTP. Call 1800 1234", "never share OTP/PIN, call 1800 11 2211", "pin code 411001",
    "share the OTP with our officer 9831122334", "password is required to login", "A/c XX4521 debited Rs 5000",
    "Call 917000012345", "Pay abcde1234f@ybl",
])
def test_what_needs_checking_is_kept(text):
    assert redact_pii(text)[0] == text


@pytest.mark.parametrize("stores", [True, False])
async def test_nothing_is_written_when_storage_is_off(live, monkeypatch, stores):
    sent = []

    class Answer:
        status_code = 200

        def json(self):
            return {"model": "m", "choices": [{"message": {"content": '{"scheme": "other", "address": "14 MG Road"}'}}]}

    async def post(self, url, json=None, **k):
        sent.append(json)
        return Answer()

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setattr(llm_client.httpx.AsyncClient, "post", post)
    monkeypatch.setattr(SerpClient, "_call", lambda self, r, t: NO_RESULTS)
    settings = Settings(_env_file=None)
    settings.scamurai_store_reports, settings.scamurai_llm_private = stores, True
    store = store_of(settings)
    await Investigator(settings, store).run(validate_input(text="482913 is your OTP. 14 MG Road, call 98311 22334"))
    count = {t: store._conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("llm_cache", "investigations")}
    assert count == {"llm_cache": int(stores), "investigations": int(stores)}
    assert store._conn.execute("SELECT group_concat(params, '') FROM search_cache").fetchone()[0] == ""
    assert "482913" not in json.dumps(sent[0]["messages"])
    assert sent[0]["provider"] == {"data_collection": "deny", "zdr": True}


async def test_ai_limit_is_configurable(live, monkeypatch):
    calls = []

    async def post(self, *a, **k):
        calls.append(a)
        raise llm_client.httpx.ConnectError("x")

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setattr(llm_client.httpx.AsyncClient, "post", post)
    settings = Settings(_env_file=None)
    store = store_of(settings)
    store.usage_incr(llm=500)
    for limit, expected in ((48, 0), (1000, 1), (0, 2)):
        settings.scamurai_llm_daily_limit = limit
        await llm_client.LLMClient(settings, store).complete_json(
            system="s", user_text="u", image_jpeg=None, cache_key=str(limit), replay_key="", prompt_version="v")
        assert len(calls) == expected


@pytest.mark.parametrize("status,body,calls,error", [
    (503, "screening unavailable", 2, "llm_http_503"), (429, "busy upstream", 2, "llm_rate_limited"),
    (429, "Rate limit exceeded: free-models-per-day", 1, "llm_daily_limit"), (401, "", 1, "llm_http_401"),
])
async def test_ai_reader_retries_only_what_can_recover(live, monkeypatch, status, body, calls, error):
    sent = []

    async def post(self, *a, **k):
        sent.append(a)
        return llm_client.httpx.Response(status, text=body)

    async def no_wait(_):
        return None

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setattr(llm_client.httpx.AsyncClient, "post", post)
    monkeypatch.setattr(llm_client.asyncio, "sleep", no_wait)
    settings = Settings(_env_file=None)
    result = await llm_client.LLMClient(settings, store_of(settings)).complete_json(
        system="s", user_text="u", image_jpeg=None, cache_key="k", replay_key="", prompt_version="v")
    assert (len(sent), result.error) == (calls, error)


def test_privacy_page_names_the_operator_safely(env):
    env.setenv("SCAMURAI_OPERATOR", "<b>Asha</b> Trust")
    env.setenv("SCAMURAI_OPERATOR_CONTACT", "privacy@example.org")
    with TestClient(app(), base_url=BASE) as c:
        page = c.get("/privacy").text
    assert "&lt;b&gt;Asha&lt;/b&gt; Trust · privacy@example.org" in page and "{{" not in page


def test_restart_lets_a_running_check_finish(live, monkeypatch):
    monkeypatch.setattr(SerpClient, "_call", lambda self, r, t: time.sleep(1.2) or NO_RESULTS)
    get_settings.cache_clear()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app(), host="127.0.0.1", port=port, log_level="critical",
                                           timeout_graceful_shutdown=20))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    import httpx

    with httpx.stream("POST", f"http://127.0.0.1:{port}/api/investigations", data=TEXT, timeout=20) as r:
        lines = r.iter_lines()
        assert json.loads(next(lines))["type"] == "accepted"
        server.should_exit = True  # what a restart does
        assert json.loads(list(lines)[-1])["type"] == "report"
    thread.join(10)
    assert not thread.is_alive()
