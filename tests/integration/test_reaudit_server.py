"""Server and operations regressions: access, deletion, limits and slow or oversized requests."""

import asyncio
import io
import json
import threading
import time
import warnings
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from scamurai import cli
from scamurai.config import Settings, get_settings, startup_problem
from scamurai.errors import InputError, ScamuraiError
from scamurai.ingest import images
from scamurai.ingest.validate import validate_input
from scamurai.investigate.orchestrator import Investigator
from scamurai.llm.client import LLMClient
from scamurai.serp.client import SerpClient
from scamurai.store import Store
from scamurai.web import app as web

BASE = "http://127.0.0.1:8000"
TEXT = {"text": "Hello, please call 98311 22334 regarding your parcel."}
NAME = "Zebulon Quixley"
LONG_TOKEN = "a-long-enough-shared-token"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no .env file
    for key, value in {"SCAMURAI_MODE": "replay", "SCAMURAI_DATA_DIR": str(tmp_path), "SERPAPI_API_KEY": "",
                       "OPENROUTER_API_KEY": "", "SCAMURAI_RATE_LIMIT_PER_10MIN": "1000", "SCAMURAI_HOST": "127.0.0.1",
                       "SCAMURAI_ALLOWED_HOSTS": "", "SCAMURAI_ACCESS_TOKEN": ""}.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def app():
    get_settings.cache_clear()
    return web.create_app()


def store() -> Store:
    return Store(Settings(_env_file=None).db_path)


def rows(s: Store, sql: str) -> list:
    return s._conn.execute(sql).fetchall()


async def call(application, *, path="/api/investigations", method="POST", headers=None, receive=None,
               body=b"text=hello+there+98311+22334"):
    """One request straight into the ASGI app. Returns (status, headers, body)."""
    all_headers = {"host": "127.0.0.1:8000", "content-type": "application/x-www-form-urlencoded", **(headers or {})}
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode(), "root_path": "", "query_string": b"",
             "headers": [(k.encode(), v.encode("latin-1")) for k, v in all_headers.items()],
             "client": ("127.0.0.1", 5000), "server": ("127.0.0.1", 8000)}
    sent: list = []
    given = False

    async def whole_body():
        nonlocal given
        if given:
            await asyncio.Event().wait()
        given = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    await asyncio.wait_for(application(scope, receive or whole_body, send), 20)
    start = sent[0]
    return (start["status"], {k.decode(): v.decode() for k, v in start["headers"]},
            b"".join(m.get("body", b"") for m in sent[1:]))


# ------------------------------------------------------------------ 1: public server without tokens
@pytest.mark.parametrize("extra", [{"SCAMURAI_ALLOWED_HOSTS": "scam.example.org"}, {"SCAMURAI_HOST": "0.0.0.0"}])
def test_public_server_without_tokens_refuses_to_start(env, extra):
    env.setenv("SCAMURAI_MODE", "live")
    for key, value in extra.items():
        env.setenv(key, value)
    with pytest.raises(RuntimeError, match="access control"):
        app()
    store().token_create("Asha")
    app()


def test_demo_on_this_machine_needs_no_token(env):
    env.setenv("SCAMURAI_ALLOWED_HOSTS", "demo.example.org")
    app()
    env.setenv("SCAMURAI_MODE", "live")
    env.setenv("SCAMURAI_ALLOWED_HOSTS", "localhost,127.0.0.1")
    app()


# ------------------------------------------------------------------ 2, 3, 6: AI readings and deletion
@pytest.fixture
def live(env):
    env.setenv("SCAMURAI_MODE", "live")
    env.setenv("SERPAPI_API_KEY", "test-key")
    env.setenv("OPENROUTER_API_KEY", "test-key")
    calls = {"llm": 0, "hang": False}

    async def post(self, url, **kw):
        calls["llm"] += 1
        await asyncio.sleep(0.05)
        content = json.dumps({"language": "en", "persons": [NAME], "organisations": [NAME]})
        return httpx.Response(200, json={"model": "m", "choices": [{"message": {"content": content}}]},
                              request=httpx.Request("POST", url))

    async def search(self, *a, **kw):
        if calls["hang"]:
            await asyncio.Event().wait()
        return {"organic_results": [{"title": "t", "link": "https://example.com", "snippet": "s"}]}

    async def no_credits(self, max_age_s=600):
        return None

    env.setattr(httpx.AsyncClient, "post", post)
    env.setattr(SerpClient, "credits_left", no_credits)
    env.setattr(SerpClient, "_call_with_retry", search)
    get_settings.cache_clear()
    return calls


def message(suffix=""):
    return validate_input(text=f"I am {NAME} from the bank, call 98311 22334 now {suffix}")


async def nothing(_):
    pass


async def test_reading_is_kept_with_its_report_and_erased_with_it(live):
    s = store()
    investigator = Investigator(Settings(_env_file=None), s)
    await investigator.run(message(), nothing)
    assert rows(s, "SELECT count(*) FROM llm_cache") == [(1,)]
    await investigator.run(message(), nothing)
    assert live["llm"] == 1  # the second check used the stored reading
    assert s.delete_all() == 2
    assert rows(s, "SELECT count(*) FROM llm_cache") == [(0,)]
    for path in Path(s._path).parent.glob("scamurai.sqlite3*"):
        assert NAME.encode() not in path.read_bytes(), path.name
    assert rows(s, "PRAGMA secure_delete") == [(1,)]


async def test_cancelled_check_keeps_no_reading(live):
    live["hang"] = True
    s = store()
    read = asyncio.Event()

    async def emit(event):
        if event["type"] == "claims":
            read.set()

    task = asyncio.create_task(Investigator(Settings(_env_file=None), s).run(message(), emit))
    await asyncio.wait_for(read.wait(), 10)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    await asyncio.sleep(0)
    assert live["llm"] == 1 and s._staged == {}
    assert rows(s, "SELECT count(*) FROM llm_cache") == [(0,)]


def test_short_retention_applies_to_ai_readings(env):
    s = store()
    s.llm_put("k", "m", "v", {"data": {}})
    s.save_investigation({"id": "a"}, None, llm_key="k")
    s._conn.execute("UPDATE llm_cache SET created_at = created_at - 2 * 86400")
    assert s.llm_get("k", max_age_s=86400) is None
    assert s.llm_get("k") is not None
    s.prune(retention_days=1)
    assert rows(s, "SELECT count(*) FROM llm_cache") == [(0,)]


def test_prune_removes_readings_that_have_no_report(env):
    s = store()
    s.llm_put("orphan", "m", "v", {"data": {}})
    s.prune()
    assert rows(s, "SELECT count(*) FROM llm_cache") == [(0,)]


# ------------------------------------------------------------------ 4: shutdown leaves no write-ahead log
def test_shutdown_closes_the_database(env):
    application = app()
    with TestClient(application, base_url=BASE) as c:
        assert c.post("/api/investigations", data=TEXT).status_code == 200
    db = Settings(_env_file=None).db_path
    wal = db.with_name(db.name + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0


def test_restore_steps_are_documented():
    text = (Path(__file__).parents[2] / "docs" / "DEPLOY.md").read_text(encoding="utf-8")
    assert "scamurai.sqlite3-wal" in text and "scamurai.sqlite3-shm" in text


# ------------------------------------------------------------------ 5: queue cap
async def test_held_back_uploads_cannot_pass_the_queue_cap(env):
    env.setenv("SCAMURAI_MAX_CONCURRENT_INVESTIGATIONS", "1")
    env.setenv("SCAMURAI_MAX_QUEUED_INVESTIGATIONS", "2")
    application = app()
    go = asyncio.Event()

    def held():
        given = False

        async def receive():
            nonlocal given
            if given:
                await asyncio.Event().wait()
            await go.wait()
            given = True
            return {"type": "http.request", "body": b"text=hello+98311+22334", "more_body": False}

        return receive

    tasks = [asyncio.create_task(call(application, receive=held())) for _ in range(10)]
    await asyncio.sleep(0.2)
    go.set()
    statuses = sorted(r[0] for r in await asyncio.gather(*tasks))
    assert statuses == [200] * 3 + [503] * 7
    assert (await call(application))[0] == 200


async def test_every_way_out_frees_the_queue_slot(env):
    env.setenv("SCAMURAI_MAX_CONCURRENT_INVESTIGATIONS", "1")
    env.setenv("SCAMURAI_MAX_QUEUED_INVESTIGATIONS", "0")
    application = app()

    async def gone():
        return {"type": "http.disconnect"}

    for _ in range(3):
        assert (await call(application, body=b"text="))[0] == 422
        assert (await call(application, headers={"content-type": "multipart/form-data"}))[0] == 400
        await call(application, receive=gone)
        assert (await call(application, headers={"content-length": str(10**9)}))[0] == 413
    assert (await call(application))[0] == 200


# ------------------------------------------------------------------ 7: images
def png(width, height) -> bytes:
    out = io.BytesIO()
    Image.new("L", (width, height)).save(out, "PNG")
    return out.getvalue()


def test_oversized_image_is_refused_before_decoding(monkeypatch):
    data = png(4200, 4200)
    monkeypatch.setattr(Image.Image, "load", lambda self: pytest.fail("pixels were decoded"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(InputError) as refused:
            images.prepare_image(data)
    assert refused.value.status == 413


def test_one_image_is_decoded_at_a_time(monkeypatch):
    real, running, peak = images._decode, [], []

    def watched(data):
        running.append(1)
        peak.append(len(running))
        time.sleep(0.05)
        try:
            return real(data)
        finally:
            running.pop()

    monkeypatch.setattr(images, "_decode", watched)
    threads = [threading.Thread(target=images.prepare_image, args=(png(64, 64),)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert max(peak) == 1 and len(peak) == 4


# ------------------------------------------------------------------ 8: tokens
def test_wrong_tokens_in_a_header_are_limited(env):
    _, token = store().token_create("Asha")
    with TestClient(app(), base_url=BASE) as c:
        for _ in range(3):
            assert c.get("/api/health", headers={"X-Scamurai-Token": token}).status_code == 200
        codes = [c.get("/api/health", headers={"X-Scamurai-Token": f"guess{i}"}).status_code for i in range(12)]
        assert codes == [401] * 10 + [429] * 2
        # once blocked, a right guess looks the same as a wrong one
        assert c.get("/api/health", headers={"X-Scamurai-Token": token}).status_code == 429
        assert c.post("/api/login", data={"token": token}).status_code == 429


def test_successful_sign_ins_are_not_counted_as_attempts(env):
    _, token = store().token_create("Asha")
    with TestClient(app(), base_url=BASE) as c:
        assert {c.post("/api/login", data={"token": token}).status_code for _ in range(15)} == {200}
        assert c.get("/api/health").status_code == 200


def test_short_shared_token_is_refused(env):
    env.setenv("SCAMURAI_ACCESS_TOKEN", "short-token")
    with pytest.raises(RuntimeError, match="at least 16"):
        app()
    with pytest.raises(SystemExit, match="at least 16"):
        cli.main(["serve"])
    get_settings.cache_clear()
    assert startup_problem(Settings(_env_file=None, scamurai_access_token=LONG_TOKEN), False) is None


# ------------------------------------------------------------------ 9: errors keep the security headers
@pytest.mark.parametrize("headers", [{"origin": "http://["}, {"host": "[::1"}, {"host": "localhost:abc"}])
async def test_malformed_headers_never_cause_a_bare_error(env, headers):
    status, got, _ = await call(app(), path="/api/logout", headers=headers, body=b"")
    assert status < 500 and "content-security-policy" in got
    if "origin" in headers:
        assert status == 403


def test_unexpected_error_keeps_the_security_headers(env):
    def broken(self):
        raise RuntimeError("boom " + NAME)

    application = app()
    env.setattr(Store, "usage_get", broken)
    with TestClient(application, base_url=BASE) as c:
        r = c.get("/api/health")
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal"
    assert "content-security-policy" in r.headers and NAME not in r.text


# ------------------------------------------------------------------ 10: serve --host
def test_serve_accepts_its_own_address(env):
    import uvicorn

    env.setenv("SCAMURAI_ACCESS_TOKEN", LONG_TOKEN)
    seen = []

    def run(*args, **kwargs):
        for url in ("http://192.168.1.20:8000", "http://[fd00::5]:8000"):
            seen.append(TestClient(web.create_app(), base_url=url).get("/").status_code)

    env.setattr(uvicorn, "run", run)
    cli.main(["serve", "--host", "192.168.1.20"])
    assert seen[0] == 200
    seen.clear()
    cli.main(["serve", "--host", "fd00::5"])
    assert seen[1] == 200


# ------------------------------------------------------------------ 11: daily AI limit
async def test_parallel_readings_cannot_pass_the_daily_limit(live):
    s = store()
    client = LLMClient(Settings(_env_file=None, scamurai_llm_daily_limit=1), s)
    results = await asyncio.gather(*[
        client.complete_json(system="s", user_text=str(i), image_jpeg=None, cache_key=str(i), replay_key="",
                             prompt_version="1") for i in range(4)])
    assert live["llm"] == 1 and s.usage_get()["llm_calls"] == 1
    assert [r.error for r in results].count("llm_daily_limit") == 3


async def test_reading_that_was_never_sent_is_not_counted(live, env):
    async def refused(self, url, **kw):
        raise httpx.ConnectError("no route")

    env.setattr(httpx.AsyncClient, "post", refused)
    s = store()
    result = await LLMClient(Settings(_env_file=None), s).complete_json(
        system="s", user_text="x", image_jpeg=None, cache_key="x", replay_key="", prompt_version="1")
    assert result.error.startswith("llm_network") and s.usage_get()["llm_calls"] == 0


# ------------------------------------------------------------------ 12: slow and oversized bodies
async def test_slow_body_is_cut_off(env):
    env.setattr(web, "BODY_TIMEOUT_S", 0.3)
    env.setenv("SCAMURAI_MAX_CONCURRENT_INVESTIGATIONS", "1")
    env.setenv("SCAMURAI_MAX_QUEUED_INVESTIGATIONS", "0")
    application = app()

    async def stalled():
        await asyncio.Event().wait()

    for path in ("/api/login", "/api/investigations"):
        status, headers, _ = await call(application, path=path, receive=stalled)
        assert status == 408 and "content-security-policy" in headers
    assert (await call(application))[0] == 200


async def test_sign_in_body_has_a_small_cap(env):
    application = app()
    big = b"token=" + b"x" * 20_000
    status, headers, _ = await call(application, path="/api/login", body=big,
                                    headers={"content-length": str(len(big))})
    assert status == 413 and "content-security-policy" in headers
    assert (await call(application, path="/api/login", body=big))[0] == 413  # no declared size


def test_proxy_times_out_slow_requests():
    text = (Path(__file__).parents[2] / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert "read_header" in text and "read_body" in text


# ------------------------------------------------------------------ 13: failed checks
@pytest.mark.parametrize(("searches", "error", "left"), [
    (0, ScamuraiError("x", "y"), 0), (0, RuntimeError("boom"), 0), (1, RuntimeError("boom"), 1)])
def test_failed_check_is_given_back_unless_a_search_was_billed(env, searches, error, left):
    owner, token = store().token_create("Asha", daily_checks=1)

    async def fail(self, inp, emit, **kw):
        async def search():
            for _ in range(searches):
                assert self.store.usage_reserve_serp(80)

        await asyncio.create_task(search())  # searches run in child tasks
        raise error

    env.setattr(Investigator, "run", fail)
    with TestClient(app(), base_url=BASE, headers={"X-Scamurai-Token": token}) as c:
        assert c.post("/api/investigations", data=TEXT).status_code == 200
    assert rows(store(), f"SELECT checks FROM user_usage WHERE owner = '{owner}'") == [(left,)]
