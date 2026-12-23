"""Runtime configuration, read from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent

# Free OpenRouter models, tried in order (OpenRouter `models` fallback). Free models churn:
# `scamurai doctor` verifies these still exist.
VISION_MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
]
# Nemotron first: Gemma is usually rate-limited on the free pool.
TEXT_MODELS = list(VISION_MODELS)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      populate_by_name=True)

    serpapi_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None

    scamurai_mode: Literal["live", "replay"] = "live"
    scamurai_data_dir: Path = Path("data")
    scamurai_recordings_dir: Path = PACKAGE_DIR / "demo" / "recordings"

    # SerpApi budget
    scamurai_max_searches: int = 8
    scamurai_daily_search_cap: int = 80
    scamurai_min_credits_reserve: int = 10
    scamurai_cache_ttl_hours: float | None = None
    scamurai_serp_concurrency: int = 4
    scamurai_serp_timeout_s: float = 25
    # Ask SerpApi for fresh results instead of its own one-hour cache (costs a credit per search; for demos and benchmarks)
    scamurai_serpapi_no_cache: bool = False
    scamurai_lens_timeout_s: float = 90  # Lens on an uploaded screenshot measured 40-47 s
    scamurai_jobs_timeout_s: float = 60  # Google Jobs routinely takes 25-50 s
    scamurai_search_phase_budget_s: float = 110

    # LLM
    scamurai_vision_models: list[str] = Field(default_factory=lambda: list(VISION_MODELS))
    scamurai_text_models: list[str] = Field(default_factory=lambda: list(TEXT_MODELS))
    scamurai_llm_timeout_s: float = 120
    scamurai_llm_max_tokens: int = 6000
    # AI readings per UTC day for the whole server. The free OpenRouter allowance is 50; raise it on a paid plan
    # (0 = no limit).
    scamurai_llm_daily_limit: int = 48
    # Only use AI providers that keep nothing and don't train on requests. Free models usually don't qualify, so turn
    # this on together with paid models.
    scamurai_llm_private: bool = False
    # Extraction copies facts; it doesn't need the model to "think". Measured on the same message with
    # Nemotron: reasoning off 2.6 s / 317 tokens vs low 22.2 s / 2,061 tokens, with identical extraction.
    scamurai_llm_reasoning: Literal["off", "low", "medium", "high"] = "off"

    # Storage / privacy
    # Off: nothing about a message is written to disk (no reports, no AI readings).
    scamurai_store_reports: bool = True
    scamurai_report_retention_days: int = 7

    # Shown on the privacy page: who runs this server and how to reach them.
    scamurai_operator: str = ""
    scamurai_operator_contact: str = ""

    # Web
    scamurai_host: str = "127.0.0.1"
    # Hosting platforms choose the port and announce it as PORT.
    scamurai_port: int = Field(default=8000, validation_alias=AliasChoices("SCAMURAI_PORT", "PORT"))
    # An open demo for everyone: recorded examples only (needs SCAMURAI_MODE=replay). Saves nothing about visitors.
    scamurai_public_demo: bool = False
    # Header in which the hosting platform puts the visitor's address, e.g. "x-vercel-forwarded-for". Only set one
    # that the platform always overwrites, otherwise visitors can fake it.
    scamurai_client_ip_header: str = ""
    scamurai_access_token: SecretStr | None = None
    # Extra Host names to serve besides 127.0.0.1/localhost (comma-separated), e.g. when deployed.
    scamurai_allowed_hosts: str = ""
    # Addresses or networks of your own reverse proxy (comma-separated, e.g. "10.0.0.0/8"). Its X-Forwarded-For then
    # gives each visitor their own rate limit. Never trust an address you don't control.
    scamurai_trusted_proxies: str = "127.0.0.1,::1"
    scamurai_rate_limit_per_10min: int = 6
    scamurai_checks_per_user_per_day: int = 30  # signed-in users; a token can have its own limit (0 = no limit)
    scamurai_max_concurrent_investigations: int = 2
    scamurai_max_queued_investigations: int = 20
    scamurai_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @model_validator(mode="after")
    def _demo_saves_nothing(self) -> Settings:
        if self.scamurai_public_demo:  # visitors aren't signed in, so nobody could own a saved report
            self.scamurai_store_reports = False
        return self

    @property
    def db_path(self) -> Path:
        return self.scamurai_data_dir / "scamurai.sqlite3"

    @property
    def serpapi_configured(self) -> bool:
        return bool(self.serpapi_api_key and self.serpapi_api_key.get_secret_value().strip())

    @property
    def llm_configured(self) -> bool:
        return bool(self.openrouter_api_key and self.openrouter_api_key.get_secret_value().strip())


MIN_SHARED_TOKEN_CHARS = 16


def is_loopback(host: str) -> bool:
    name = host.strip().lower().strip("[]")
    if name == "localhost":
        return True
    try:
        return ip_address(name).is_loopback
    except ValueError:
        return False


def startup_problem(settings: Settings, has_tokens: bool) -> str | None:
    """Why the web server must not start with these settings, if there is a reason."""
    shared = settings.scamurai_access_token.get_secret_value().strip() if settings.scamurai_access_token else ""
    if shared and len(shared) < MIN_SHARED_TOKEN_CHARS:
        return (f"SCAMURAI_ACCESS_TOKEN is too short: use at least {MIN_SHARED_TOKEN_CHARS} characters, "
                "or remove it and create one token per person with `scamurai token create NAME`.")
    local_bind = is_loopback(settings.scamurai_host)
    extra = [h.strip() for h in settings.scamurai_allowed_hosts.split(",") if h.strip()]
    public = not local_bind or not all(is_loopback(h) for h in extra)
    demo_here = settings.scamurai_mode == "replay" and local_bind
    if settings.scamurai_public_demo:
        if settings.scamurai_mode != "replay":
            return ("SCAMURAI_PUBLIC_DEMO opens the server to everyone, so it only works with recorded examples. "
                    "Set SCAMURAI_MODE=replay as well.")
        return None
    if public and not demo_here and not shared and not has_tokens:
        return ("Refusing to start: this server is reachable by other people (public host or address) and has no "
                "access control. Create a user with `scamurai token create NAME`, or set SCAMURAI_ACCESS_TOKEN.")
    return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
