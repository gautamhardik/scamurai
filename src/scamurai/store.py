"""SQLite store: SerpApi cache, LLM cache, investigation records and daily usage counters.

One file, stdlib only. Calls are short and serialized with a lock, so they're safe to make
from the event loop.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import sqlite3
import threading
import time
import zlib
from contextlib import suppress
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS search_cache (
    key TEXT PRIMARY KEY,
    engine TEXT NOT NULL,
    params TEXT NOT NULL,
    body BLOB NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    hits INTEGER NOT NULL DEFAULT 0,
    last_hit_at INTEGER
);
CREATE TABLE IF NOT EXISTS llm_cache (
    key TEXT PRIMARY KEY,
    model TEXT,
    prompt_version TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    created_at INTEGER NOT NULL,
    input_kinds TEXT NOT NULL,
    scam_type TEXT,
    level TEXT,
    score INTEGER,
    confidence TEXT,
    searches INTEGER,
    cache_hits INTEGER,
    latency_ms INTEGER,
    errors TEXT,
    report BLOB,
    owner TEXT NOT NULL DEFAULT 'local',
    llm_key TEXT
);
CREATE TABLE IF NOT EXISTS access_tokens (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    hash TEXT NOT NULL UNIQUE,
    daily_checks INTEGER,
    created_at INTEGER NOT NULL,
    revoked_at INTEGER
);
CREATE TABLE IF NOT EXISTS user_usage (
    day TEXT NOT NULL,
    owner TEXT NOT NULL,
    checks INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, owner)
);
CREATE TABLE IF NOT EXISTS feedback (
    investigation_id TEXT NOT NULL,
    owner TEXT NOT NULL,
    vote TEXT NOT NULL,
    level TEXT,
    score INTEGER,
    scheme TEXT,
    flags TEXT,
    created_at INTEGER NOT NULL,
    PRIMARY KEY (investigation_id, owner)
);
CREATE TABLE IF NOT EXISTS usage (
    day TEXT PRIMARY KEY,
    serp_calls INTEGER NOT NULL DEFAULT 0,
    llm_calls INTEGER NOT NULL DEFAULT 0
);
"""

LLM_CACHE_TTL_S = 7 * 24 * 3600
MAX_STAGED_READINGS = 64

# Billed searches of the check running in this context, as a one-item list shared with its child tasks.
SEARCH_SPEND: ContextVar[list[int] | None] = ContextVar("search_spend", default=None)


def _count_spend(n: int) -> None:
    spend = SEARCH_SPEND.get()
    if spend is not None:
        spend[0] += n


def _pack(obj: Any) -> bytes:
    return zlib.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _unpack(blob: bytes) -> Any:
    return json.loads(zlib.decompress(blob).decode("utf-8"))


class Store:
    def __init__(self, path: Path | str) -> None:
        path = Path(path)
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._lock = threading.Lock()
        # AI readings waiting for their report to be saved: memory only, so a check that stops leaves nothing.
        self._staged: dict[str, tuple[str | None, str, str, int]] = {}
        self.open()

    def open(self) -> None:
        """Connect, or connect again after `close`."""
        path = self._path
        with self._lock:
            self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
            self.closed = False
            self._conn.execute("PRAGMA secure_delete=ON")  # deleted content is overwritten, not just unlinked
            if str(path) != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(_SCHEMA)
            have = {r[1] for r in self._conn.execute("PRAGMA table_info(investigations)")}
            for column, ddl in (("owner", "TEXT NOT NULL DEFAULT 'local'"), ("llm_key", "TEXT")):
                if column not in have:  # database from an earlier version
                    self._conn.execute(f"ALTER TABLE investigations ADD COLUMN {column} {ddl}")

    # ---------------------------------------------------------------- search cache
    def cache_get(self, key: str) -> dict | None:
        now = int(time.time())
        with self._lock:
            row = self._conn.execute(
                "SELECT body, expires_at FROM search_cache WHERE key = ?", (key,)
            ).fetchone()
            if row is None or row[1] < now:
                return None
            self._conn.execute(
                "UPDATE search_cache SET hits = hits + 1, last_hit_at = ? WHERE key = ?", (now, key)
            )
        return _unpack(row[0])

    def cache_put(self, key: str, engine: str, body: dict, ttl_s: float) -> None:
        """The query isn't stored (it holds the searched number or UPI ID); the key is a hash of it."""
        now = int(time.time())
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO search_cache (key, engine, params, body, created_at, expires_at, hits)"
                " VALUES (?, ?, ?, ?, ?, ?, 0)",
                (key, engine, "", _pack(body), now, now + int(ttl_s)),
            )

    def cache_clear(self, engine: str | None = None) -> int:
        with self._lock:
            if engine:
                cur = self._conn.execute("DELETE FROM search_cache WHERE engine = ?", (engine,))
            else:
                cur = self._conn.execute("DELETE FROM search_cache")
            return cur.rowcount

    # ---------------------------------------------------------------- llm cache
    def llm_get(self, key: str, *, max_age_s: float = LLM_CACHE_TTL_S) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT body, created_at FROM llm_cache WHERE key = ?", (key,)
            ).fetchone()
        if row is None or row[1] + min(max_age_s, LLM_CACHE_TTL_S) < time.time():
            return None
        return json.loads(row[0])

    def llm_put(self, key: str, model: str | None, prompt_version: str, body: dict) -> None:
        with self._lock:
            self._llm_insert(key, (model, prompt_version, json.dumps(body, ensure_ascii=False), int(time.time())))

    def llm_stage(self, key: str, model: str | None, prompt_version: str, body: dict) -> None:
        """Hold a reading until `save_investigation` names it. Dropped when the calling task ends."""
        with self._lock:
            self._staged[key] = (model, prompt_version, json.dumps(body, ensure_ascii=False), int(time.time()))
            while len(self._staged) > MAX_STAGED_READINGS:
                del self._staged[next(iter(self._staged))]
        try:
            task = asyncio.current_task()
        except RuntimeError:  # no event loop
            task = None
        if task is not None:
            task.add_done_callback(lambda _: self._staged.pop(key, None))

    def _llm_insert(self, key: str, row: tuple[str | None, str, str, int]) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO llm_cache (key, model, prompt_version, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (key, *row),
        )

    # ---------------------------------------------------------------- investigations
    def save_investigation(self, row: dict[str, Any], report: dict | None, *, owner: str = "local",
                           llm_key: str | None = None) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO investigations (id, created_at, input_kinds, scam_type, level, score,"
                " confidence, searches, cache_hits, latency_ms, errors, report, owner, llm_key)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    int(time.time()),
                    ",".join(row.get("input_kinds", [])),
                    row.get("scam_type"),
                    row.get("level"),
                    row.get("score"),
                    row.get("confidence"),
                    row.get("searches"),
                    row.get("cache_hits"),
                    row.get("latency_ms"),
                    json.dumps(row.get("errors", [])),
                    _pack(report) if report is not None else None,
                    owner,
                    llm_key,
                ),
            )
            staged = self._staged.pop(llm_key, None) if llm_key else None
            if llm_key and staged is not None:
                self._llm_insert(llm_key, staged)

    def get_report(self, investigation_id: str, *, owner: str = "local", retention_days: int = 7) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT report FROM investigations WHERE id = ? AND owner = ? AND created_at >= ?",
                (investigation_id, owner, int(time.time()) - retention_days * 86400),
            ).fetchone()
        if row is None or row[0] is None:
            return None
        return _unpack(row[0])

    def delete_report(self, investigation_id: str, *, owner: str = "local") -> bool:
        """Erase a report together with the AI reading and any feedback behind it."""
        deleted = self._delete(investigation_id, owner)
        if deleted:
            self._truncate_wal()
        return deleted

    def _delete(self, investigation_id: str, owner: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT llm_key FROM investigations WHERE id = ? AND owner = ?", (investigation_id, owner)
            ).fetchone()
            if row is None:
                return False
            if row[0]:
                self._conn.execute("DELETE FROM llm_cache WHERE key = ?", (row[0],))
            self._conn.execute("DELETE FROM feedback WHERE investigation_id = ? AND owner = ?", (investigation_id, owner))
            self._conn.execute("DELETE FROM investigations WHERE id = ? AND owner = ?", (investigation_id, owner))
        return True

    def delete_all(self, *, owner: str = "local") -> int:
        with self._lock:
            ids = [r[0] for r in self._conn.execute("SELECT id FROM investigations WHERE owner = ?", (owner,))]
        deleted = sum(self._delete(i, owner) for i in ids)
        if deleted:
            self._truncate_wal()
        return deleted

    def _truncate_wal(self) -> None:
        """Move the write-ahead log into the database and empty it, so deleted content doesn't linger there."""
        with self._lock, suppress(sqlite3.Error):
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def save_feedback(self, investigation_id: str, vote: str, *, owner: str = "local") -> bool:
        """A vote on the verdict, with the verdict but none of the message."""
        report = self.get_report(investigation_id, owner=owner)
        if report is None:
            return False
        flags = ",".join(sorted(f["code"] for f in report["flags"]))
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO feedback (investigation_id, owner, vote, level, score, scheme, flags, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (investigation_id, owner, vote, report["level"], report["score"], report["scheme"], flags,
                 int(time.time())),
            )
        return True

    def feedback_rows(self) -> list[dict[str, Any]]:
        columns = ("vote", "level", "score", "scheme", "flags", "created_at")
        with self._lock:
            rows = self._conn.execute(f"SELECT {', '.join(columns)} FROM feedback ORDER BY created_at DESC").fetchall()
        return [dict(zip(columns, r, strict=True)) for r in rows]

    # ---------------------------------------------------------------- access tokens
    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()  # tokens are 256-bit random: no slow hash needed

    def token_create(self, name: str, daily_checks: int | None = None) -> tuple[str, str]:
        """Returns (id, token). Only a hash of the token is kept, so it can't be shown again."""
        token_id, token = secrets.token_hex(4), "sc_" + secrets.token_urlsafe(32)
        with self._lock:
            self._conn.execute(
                "INSERT INTO access_tokens (id, name, hash, daily_checks, created_at) VALUES (?, ?, ?, ?, ?)",
                (token_id, name, self._token_hash(token), daily_checks, int(time.time())),
            )
        return token_id, token

    def token_find(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, daily_checks FROM access_tokens WHERE hash = ? AND revoked_at IS NULL",
                (self._token_hash(token),),
            ).fetchone()
        return {"id": row[0], "daily_checks": row[1]} if row else None

    def token_revoke(self, token_id: str) -> bool:
        with self._lock:
            return self._conn.execute("UPDATE access_tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                                      (int(time.time()), token_id)).rowcount > 0

    def token_list(self) -> list[dict[str, Any]]:
        columns = ("id", "name", "daily_checks", "created_at", "revoked_at")
        with self._lock:
            rows = self._conn.execute(f"SELECT {', '.join(columns)} FROM access_tokens ORDER BY created_at").fetchall()
        return [dict(zip(columns, r, strict=True)) for r in rows]

    def user_reserve(self, owner: str, limit: int) -> bool:
        """Count one check for this user today, unless that would pass their limit (0 = no limit)."""
        day = self.usage_day()
        with self._lock:
            self._conn.execute("INSERT OR IGNORE INTO user_usage (day, owner, checks) VALUES (?, ?, 0)", (day, owner))
            return self._conn.execute(
                "UPDATE user_usage SET checks = checks + 1 WHERE day = ? AND owner = ? AND (? = 0 OR checks < ?)",
                (day, owner, limit, limit),
            ).rowcount > 0

    def user_release(self, owner: str, day: str) -> None:
        """Give back a check that failed before it cost anything."""
        with self._lock:
            self._conn.execute(
                "UPDATE user_usage SET checks = checks - 1 WHERE day = ? AND owner = ? AND checks > 0", (day, owner)
            )

    # ---------------------------------------------------------------- usage
    @staticmethod
    def usage_day() -> str:
        """The counters' day is the UTC date: OpenRouter's free allowance resets at 00:00 UTC (05:30 IST)."""
        return datetime.now(UTC).date().isoformat()

    def usage_incr(self, *, serp: int = 0, llm: int = 0, day: str | None = None) -> None:
        day = day or self.usage_day()
        _count_spend(serp)
        with self._lock:
            self._conn.execute(
                "INSERT INTO usage (day, serp_calls, llm_calls) VALUES (?, ?, ?)"
                " ON CONFLICT(day) DO UPDATE SET serp_calls = serp_calls + excluded.serp_calls,"
                " llm_calls = llm_calls + excluded.llm_calls",
                (day, serp, llm),
            )

    def usage_reserve_serp(self, cap: int) -> bool:
        """Count one search, unless today's cap is reached. One statement, so parallel checks can't overshoot."""
        day = self.usage_day()
        with self._lock:
            self._conn.execute("INSERT OR IGNORE INTO usage (day) VALUES (?)", (day,))
            reserved = self._conn.execute(
                "UPDATE usage SET serp_calls = serp_calls + 1 WHERE day = ? AND serp_calls < ?", (day, cap)
            ).rowcount > 0
        if reserved:
            _count_spend(1)
        return reserved

    def usage_reserve_llm(self, limit: int, *, day: str | None = None) -> bool:
        """Count one AI reading before it is sent, unless that would pass the day's limit (0 = no limit)."""
        day = day or self.usage_day()
        with self._lock:
            self._conn.execute("INSERT OR IGNORE INTO usage (day) VALUES (?)", (day,))
            return self._conn.execute(
                "UPDATE usage SET llm_calls = llm_calls + 1 WHERE day = ? AND (? = 0 OR llm_calls < ?)",
                (day, limit, limit),
            ).rowcount > 0

    def usage_get(self, day: str | None = None) -> dict[str, int]:
        day = day or self.usage_day()
        with self._lock:
            row = self._conn.execute(
                "SELECT serp_calls, llm_calls FROM usage WHERE day = ?", (day,)
            ).fetchone()
        return {"serp_calls": row[0], "llm_calls": row[1]} if row else {"serp_calls": 0, "llm_calls": 0}

    # ---------------------------------------------------------------- maintenance
    def prune(self, *, max_cache_rows: int = 5000, retention_days: int = 7) -> None:
        now = int(time.time())
        with self._lock:
            # databases from earlier versions also hold the searched numbers in `params`
            self._conn.execute("UPDATE search_cache SET params = '' WHERE params != ''")
            self._conn.execute("DELETE FROM search_cache WHERE expires_at < ?", (now,))
            self._conn.execute(
                "DELETE FROM search_cache WHERE key IN (SELECT key FROM search_cache"
                " ORDER BY COALESCE(last_hit_at, created_at) DESC LIMIT -1 OFFSET ?)",
                (max_cache_rows,),
            )
            self._conn.execute(
                "DELETE FROM investigations WHERE created_at < ?", (now - retention_days * 86400,)
            )
            llm_ttl = min(LLM_CACHE_TTL_S, retention_days * 86400)
            self._conn.execute("DELETE FROM llm_cache WHERE created_at < ?", (now - llm_ttl,))
            # readings with no report: left by earlier versions when a check was stopped
            self._conn.execute(
                "DELETE FROM llm_cache WHERE key NOT IN"
                " (SELECT llm_key FROM investigations WHERE llm_key IS NOT NULL)"
            )
            self._conn.execute("DELETE FROM user_usage WHERE day < ?", (self._days_ago(30),))
        self._truncate_wal()

    @staticmethod
    def _days_ago(days: int) -> str:
        return datetime.fromtimestamp(time.time() - days * 86400, UTC).date().isoformat()

    def backup(self, target: Path | str) -> None:
        """A consistent copy, safe to take while the server runs."""
        copy = sqlite3.connect(str(target))
        try:
            with self._lock:
                self._conn.backup(copy)
        finally:
            copy.close()

    def ping(self) -> None:
        with self._lock:
            self._conn.execute("SELECT 1").fetchone()

    def close(self) -> None:
        if self.closed:
            return
        self._truncate_wal()
        with self._lock:
            self._conn.close()
            self.closed = True
