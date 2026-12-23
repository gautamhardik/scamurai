"""The open demo: usable by anyone, on recorded examples only, saving nothing."""

import json

import pytest
from fastapi.testclient import TestClient

from scamurai.config import Settings, get_settings
from scamurai.web import app as web

HOST = "https://scamurai-demo.example.org"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no .env file
    for key, value in {"SCAMURAI_MODE": "replay", "SCAMURAI_PUBLIC_DEMO": "true", "SCAMURAI_DATA_DIR": str(tmp_path),
                       "SERPAPI_API_KEY": "", "OPENROUTER_API_KEY": "", "SCAMURAI_HOST": "0.0.0.0",
                       "SCAMURAI_ALLOWED_HOSTS": "scamurai-demo.example.org", "SCAMURAI_ACCESS_TOKEN": ""}.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def report_of(res) -> dict:
    events = [json.loads(line) for line in res.text.splitlines()]
    return next(e["report"] for e in events if e["type"] == "report")


def test_demo_runs_examples_without_sign_in_and_saves_nothing(env) -> None:
    with TestClient(web.create_app(), base_url=HOST) as c:
        health = c.get("/api/health").json()
        assert health["public_demo"] and not health["stores_reports"] and not health["signed_in"]
        example = next(e for e in c.get("/api/examples").json() if e["id"] == "kyc_sbi_link")
        report = report_of(c.post("/api/investigations", data={"text": example["text"], "example_id": example["id"]},
                                  headers={"Origin": HOST}))
        assert report["level"] == "HIGH_RISK" and report["mode"] == "replay"
        assert c.get(f"/api/investigations/{report['id']}").status_code == 404
        assert c.get("/metrics").status_code == 404
        privacy = c.get("/privacy").text
        assert "demo on recorded examples" in privacy and "{{" not in privacy


def test_demo_refuses_live_mode(env) -> None:
    env.setenv("SCAMURAI_MODE", "live")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="recorded examples"):
        web.create_app()


def test_public_server_without_the_setting_still_refuses(env) -> None:
    env.setenv("SCAMURAI_PUBLIC_DEMO", "false")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="Refusing to start"):
        web.create_app()


def test_demo_still_refuses_unknown_hosts(env) -> None:
    with TestClient(web.create_app(), base_url="https://evil.example") as c:
        assert c.get("/").status_code == 400


def test_platform_header_gives_each_visitor_their_own_limit(env) -> None:
    env.setenv("SCAMURAI_CLIENT_IP_HEADER", "X-Vercel-Forwarded-For")
    env.setenv("SCAMURAI_RATE_LIMIT_PER_10MIN", "1")
    get_settings.cache_clear()
    with TestClient(web.create_app(), base_url=HOST) as c:
        def check(ip: str) -> int:
            return c.post("/api/investigations", data={"text": "hello there"}, headers={"X-Vercel-Forwarded-For": ip}).status_code
        assert [check("203.0.113.1"), check("203.0.113.2"), check("203.0.113.1")] == [200, 200, 429]


def test_platform_port_is_used_unless_ours_is_set(env) -> None:
    env.delenv("SCAMURAI_PORT", raising=False)
    env.setenv("PORT", "10000")
    assert Settings(_env_file=None).scamurai_port == 10000
    env.setenv("SCAMURAI_PORT", "9000")
    assert Settings(_env_file=None).scamurai_port == 9000


def test_a_shared_token_cannot_erase_everyones_reports(env) -> None:
    env.setenv("SCAMURAI_PUBLIC_DEMO", "false")
    env.setenv("SCAMURAI_ACCESS_TOKEN", "a-long-enough-shared-token")
    get_settings.cache_clear()
    with TestClient(web.create_app(), base_url=HOST) as c:
        res = c.delete("/api/investigations", headers={"X-Scamurai-Token": "a-long-enough-shared-token", "Origin": HOST})
        assert res.status_code == 403


def test_hosting_ignore_rules_keep_the_apps_own_files() -> None:
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    files = [p.relative_to(root).as_posix() for p in (root / "src").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    res = subprocess.run(["git", "-c", f"core.excludesFile={root / '.vercelignore'}", "check-ignore", "--no-index", "--stdin"],
                         input="\n".join(files).encode(), capture_output=True, cwd=root)
    assert res.returncode == 1 and not res.stdout, res.stdout[:500]
