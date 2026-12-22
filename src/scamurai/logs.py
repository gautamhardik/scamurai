"""JSON logging with secret redaction.

SerpApi takes the API key as a query parameter, and `requests` puts the full URL in
exception messages, so every log line and exception text is passed through `redact()`.
Message text supplied by users is never logged.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import time
import traceback

_REDACTIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(api_key=)[^&\s'\"]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"sk-or-v1-[A-Za-z0-9]+"), "[REDACTED]"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (re.compile(r"\b[a-f0-9]{64}\b"), "[REDACTED]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class _JsonFormatter(logging.Formatter):
    _std = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message", "asctime"}

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in self._std and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            # The type and the stack, not the message: exception texts can quote what the user pasted.
            kind, _, tb = record.exc_info
            payload["exc"] = "".join(traceback.format_tb(tb)) + (kind.__name__ if kind else "")
        return redact(json.dumps(payload, ensure_ascii=False, default=str))


_configured = False


def setup_logging(level: str = "INFO") -> None:
    global _configured
    if _configured:
        logging.getLogger().setLevel(level)
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for noisy in ("urllib3", "requests", "httpx", "httpcore", "PIL", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _configured = True


def log_event(logger: logging.Logger, event: str, **fields: object) -> None:
    logger.info(event, extra={"event": event, **fields})
