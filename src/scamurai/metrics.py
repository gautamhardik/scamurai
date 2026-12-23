"""Counters for /metrics in the Prometheus text format. In-process and content-free: no message text, numbers or IDs."""

from __future__ import annotations

import threading
from collections import defaultdict

_HELP = {
    "scamurai_checks_total": ("counter", "Finished checks by verdict"),
    "scamurai_check_errors_total": ("counter", "Checks that ended in an error, by code"),
    "scamurai_check_seconds_sum": ("counter", "Total time spent on finished checks"),
    "scamurai_searches_total": ("counter", "SerpApi searches by engine and result"),
    "scamurai_ai_reads_total": ("counter", "AI readings by result"),
    "scamurai_rejected_total": ("counter", "Requests refused, by reason"),
    "scamurai_feedback_total": ("counter", "Reader feedback on verdicts"),
    "scamurai_running": ("gauge", "Checks running now"),
    "scamurai_queued": ("gauge", "Checks waiting for a slot"),
}


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)

    def inc(self, name: str, value: float = 1, **labels: str) -> None:
        with self._lock:
            self._values[(name, tuple(sorted(labels.items())))] += value

    def get(self, name: str, **labels: str) -> float:
        with self._lock:
            return self._values.get((name, tuple(sorted(labels.items()))), 0)

    def render(self) -> str:
        with self._lock:
            values = dict(self._values)
        lines: list[str] = []
        for name, (kind, text) in _HELP.items():
            lines += [f"# HELP {name} {text}", f"# TYPE {name} {kind}"]
            for (n, labels), value in sorted(values.items()):
                if n == name:
                    tags = ",".join(f'{k}="{v}"' for k, v in labels)
                    lines.append(f"{name}{{{tags}}} {value:g}" if tags else f"{name} {value:g}")
        return "\n".join(lines) + "\n"


METRICS = Metrics()
