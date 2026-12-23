"""OpenRouter client for free models: one JSON request per investigation, cached, with
server-side model fallback and a single retry on shared-pool rate limits."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from scamurai.config import Settings
from scamurai.logs import log_event
from scamurai.metrics import METRICS
from scamurai.store import Store

log = logging.getLogger("scamurai.llm")

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


@dataclass
class LLMResult:
    data: dict[str, Any] | None
    model: str | None = None
    error: str | None = None
    cached: bool = False
    latency_ms: int = 0


def parse_json_lenient(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        value = json.loads(text[start: end + 1])
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


class LLMClient:
    def __init__(self, settings: Settings, store: Store, replay_llm: dict[str, dict] | None = None) -> None:
        self.settings = settings
        self.store = store
        self.replay = settings.scamurai_mode == "replay"
        self.replay_llm = replay_llm or {}

    @property
    def configured(self) -> bool:
        return self.settings.llm_configured

    async def complete_json(
        self,
        *,
        system: str,
        user_text: str,
        image_jpeg: bytes | None,
        cache_key: str,
        replay_key: str,
        prompt_version: str,
    ) -> LLMResult:
        if self.replay:
            rec = self.replay_llm.get(replay_key)
            if rec is None:
                return LLMResult(None, error="not_recorded")
            return LLMResult(rec.get("data"), model=rec.get("model"), cached=True)

        keep = self.settings.scamurai_store_reports  # a reading contains the message's names, numbers and addresses
        max_age = self.settings.scamurai_report_retention_days * 86400
        cached = self.store.llm_get(cache_key, max_age_s=max_age) if keep else None
        if cached is not None:
            return LLMResult(cached.get("data"), model=cached.get("model"), cached=True)

        if not self.configured:
            return LLMResult(None, error="llm_not_configured")
        limit = self.settings.scamurai_llm_daily_limit

        content: list[dict[str, Any]] = [{"type": "text", "text": user_text}]
        if image_jpeg is not None:
            content.append({
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(image_jpeg).decode()},
            })
        models = self.settings.scamurai_vision_models if image_jpeg is not None else self.settings.scamurai_text_models
        body: dict[str, Any] = {
            "models": models[:3],
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "max_tokens": self.settings.scamurai_llm_max_tokens,
            "reasoning": ({"enabled": False} if self.settings.scamurai_llm_reasoning == "off"
                          else {"effort": self.settings.scamurai_llm_reasoning}),
        }
        if self.settings.scamurai_llm_private:
            body["provider"] = {"data_collection": "deny", "zdr": True}
        headers = {
            "Authorization": "Bearer " + self.settings.openrouter_api_key.get_secret_value().strip(),  # type: ignore[union-attr]
            "HTTP-Referer": "https://github.com/gautamhardik/scamurai",
            "X-Title": "Scamurai",
        }
        started = time.perf_counter()
        deadline = started + self.settings.scamurai_llm_timeout_s  # one budget for both attempts
        error = "unknown"
        async with httpx.AsyncClient(timeout=self.settings.scamurai_llm_timeout_s) as client:
            for attempt in range(2):
                remaining = deadline - time.perf_counter()
                if remaining < 10:
                    error = "llm_timeout"
                    break
                # Counted before sending, so parallel checks can't overshoot; given back if nothing was served.
                day = self.store.usage_day()
                if not self.store.usage_reserve_llm(limit, day=day):
                    if attempt == 0:
                        METRICS.inc("scamurai_ai_reads_total", result="daily_limit")
                        return LLMResult(None, error="llm_daily_limit")
                    break
                try:
                    r = await client.post(OPENROUTER_URL, json=body, headers=headers, timeout=remaining)
                except httpx.ConnectTimeout:
                    self.store.usage_incr(llm=-1, day=day)
                    error = "llm_timeout"
                    break
                except httpx.TimeoutException:  # sent, so it stays counted
                    error = "llm_timeout"
                    break
                except httpx.HTTPError as exc:
                    self.store.usage_incr(llm=-1, day=day)
                    error = f"llm_network:{type(exc).__name__}"
                    break
                if r.status_code != 200:
                    self.store.usage_incr(llm=-1, day=day)
                if r.status_code == 429 and "per-day" in r.text:  # the account's own allowance: retrying can't help
                    error = "llm_daily_limit"
                    break
                if (r.status_code == 429 or r.status_code >= 500) and attempt == 0:
                    error = "llm_rate_limited" if r.status_code == 429 else f"llm_http_{r.status_code}"
                    await asyncio.sleep(4)
                    continue
                if r.status_code != 200:
                    error = "llm_rate_limited" if r.status_code == 429 else f"llm_http_{r.status_code}"
                    break
                try:
                    payload = r.json()
                except ValueError:
                    payload = None
                if not isinstance(payload, dict):  # e.g. an HTML error page from an upstream proxy
                    self.store.usage_incr(llm=-1, day=day)
                    error = "llm_bad_response"
                    break
                choice = (payload.get("choices") or [{}])[0]
                choice = choice if isinstance(choice, dict) else {}
                message = choice.get("message") or {}
                data = parse_json_lenient(message.get("content"))
                if data is None:
                    error = "llm_bad_json" if message.get("content") else f"llm_empty:{choice.get('finish_reason')}"
                    log_event(log, "llm_unusable", model=payload.get("model"), error=error, attempt=attempt + 1)
                    if attempt == 0:  # reasoning models sometimes spend the budget thinking: retry once
                        body["max_tokens"] = int(body["max_tokens"] * 1.5)
                        continue
                    break
                model = payload.get("model")
                latency = int((time.perf_counter() - started) * 1000)
                if keep:
                    self.store.llm_stage(cache_key, model, prompt_version, {"data": data, "model": model})
                METRICS.inc("scamurai_ai_reads_total", result="ok")
                log_event(log, "llm_call", model=model, latency_ms=latency, attempt=attempt + 1)
                return LLMResult(data, model=model, latency_ms=latency)
        METRICS.inc("scamurai_ai_reads_total", result=error.split(":")[0])
        log_event(log, "llm_failed", error=error)
        return LLMResult(None, error=error, latency_ms=int((time.perf_counter() - started) * 1000))
