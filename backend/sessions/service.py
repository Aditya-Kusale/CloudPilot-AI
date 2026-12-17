"""Persistent local CloudPilot session lifecycle (simulation only)."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.config import get_settings as app_settings

PROVIDERS = ("aws", "azure", "gcp")
ALLOWED_TIMEOUTS = (5, 10, 15, 30)
DEFAULT_TIMEOUT = int(os.getenv("SESSION_IDLE_TIMEOUT_MINUTES", "15"))
WARNING_MINUTES = int(os.getenv("SESSION_WARNING_MINUTES", "2"))


def _db_path() -> str:
    url = os.getenv("DATABASE_URL") or app_settings().database_url
    if url.startswith("sqlite:///"):
        path = url.removeprefix("sqlite:///")
        path = path.removeprefix("./")
        return path or "cloudpilot.db"
    return "cloudpilot.db"


def _now() -> datetime:
    return datetime.now(UTC)


@contextmanager
def _transaction() -> Iterator[tuple[sqlite3.Connection, datetime]]:
    """Expire and operate on one snapshot, including the timeout settings."""
    path = _db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as conn, conn:
        conn.row_factory = sqlite3.Row
        # Serialize check-then-start across clients, even on an empty database.
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cloud_sessions (
                id TEXT PRIMARY KEY, provider TEXT NOT NULL, status TEXT NOT NULL,
                started_at TEXT NOT NULL, last_activity_at TEXT NOT NULL,
                expires_at TEXT NOT NULL, ended_at TEXT, end_reason TEXT
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_cloud_sessions_status_provider
            ON cloud_sessions(status, provider)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_cloud_sessions_started
            ON cloud_sessions(started_at)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            )
        """)
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('idle_timeout_minutes', ?)",
            (str(DEFAULT_TIMEOUT),),
        )
        now = _now()
        # All timestamps are UTC ISO strings. Use the stored deadline, even
        # when no client was polling or the timeout is about to be extended.
        conn.execute(
            """UPDATE cloud_sessions
               SET status='ended', ended_at=expires_at, end_reason='idle_timeout'
               WHERE status='active' AND expires_at <= ?""",
            (now.isoformat(),),
        )
        yield conn, now


def _settings(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(
        "SELECT value FROM app_settings WHERE key='idle_timeout_minutes'"
    ).fetchone()
    return {
        "idle_timeout_minutes": int(row["value"]),
        "warning_minutes": WARNING_MINUTES,
    }


def get_settings() -> dict[str, int]:
    with _transaction() as (conn, _):
        return _settings(conn)


def set_idle_timeout(minutes: int) -> dict[str, int]:
    if minutes not in ALLOWED_TIMEOUTS:
        raise ValueError(
            f"Timeout must be one of {', '.join(map(str, ALLOWED_TIMEOUTS))} minutes"
        )
    with _transaction() as (conn, now):
        conn.execute(
            "UPDATE app_settings SET value=? WHERE key='idle_timeout_minutes'",
            (str(minutes),),
        )
        rows = conn.execute(
            "SELECT id, last_activity_at FROM cloud_sessions WHERE status='active'"
        ).fetchall()
        for row in rows:
            expires = datetime.fromisoformat(row["last_activity_at"]) + timedelta(
                minutes=minutes
            )
            if expires <= now:
                conn.execute(
                    """UPDATE cloud_sessions SET status='ended', ended_at=?, expires_at=?,
                       end_reason='idle_timeout' WHERE id=?""",
                    (now.isoformat(), now.isoformat(), row["id"]),
                )
            else:
                conn.execute(
                    "UPDATE cloud_sessions SET expires_at=? WHERE id=?",
                    (expires.isoformat(), row["id"]),
                )
        return _settings(conn)


def _serialize(row: sqlite3.Row, now: datetime) -> dict[str, Any]:
    active = row["status"] == "active"
    expires = datetime.fromisoformat(row["expires_at"])
    seconds = max(0, ceil((expires - now).total_seconds())) if active else 0
    return {
        "id": row["id"],
        "provider": row["provider"],
        "status": row["status"],
        "started_at": row["started_at"],
        "last_activity_at": row["last_activity_at"],
        "expires_at": row["expires_at"],
        "ended_at": row["ended_at"],
        "end_reason": row["end_reason"],
        "seconds_until_expiry": seconds,
        "warning": active and seconds <= WARNING_MINUTES * 60,
    }


def list_sessions() -> dict[str, Any]:
    with _transaction() as (conn, now):
        # A long-lived session can predate every entry in recent history.
        active = {
            row["provider"]: _serialize(row, now)
            for row in conn.execute(
                "SELECT * FROM cloud_sessions WHERE status='active'"
            )
        }
        rows = conn.execute(
            "SELECT * FROM cloud_sessions ORDER BY started_at DESC, rowid DESC LIMIT 25"
        )
        return {
            "providers": [
                {
                    "provider": provider,
                    "connected": False,
                    "session": active.get(provider),
                }
                for provider in PROVIDERS
            ],
            "active_sessions": len(active),
            **_settings(conn),
            "allowed_timeouts": list(ALLOWED_TIMEOUTS),
            "history": [_serialize(row, now) for row in rows],
            "simulation_only": True,
        }


def _active_session(conn: sqlite3.Connection, provider: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM cloud_sessions WHERE provider=? AND status='active'",
        (provider,),
    ).fetchone()


def _session_by_id(conn: sqlite3.Connection, session_id: str) -> sqlite3.Row:
    return conn.execute(
        "SELECT * FROM cloud_sessions WHERE id=?", (session_id,)
    ).fetchone()


def _deadline(conn: sqlite3.Connection, now: datetime) -> str:
    return (
        now + timedelta(minutes=_settings(conn)["idle_timeout_minutes"])
    ).isoformat()


def start_session(provider: str) -> dict[str, Any]:
    if provider not in PROVIDERS:
        raise ValueError("Unsupported provider")
    with _transaction() as (conn, now):
        current = _active_session(conn, provider)
        if current:
            return _serialize(current, now)
        session_id = str(uuid4())
        conn.execute(
            """INSERT INTO cloud_sessions
            (id, provider, status, started_at, last_activity_at, expires_at)
            VALUES (?, ?, 'active', ?, ?, ?)""",
            (
                session_id,
                provider,
                now.isoformat(),
                now.isoformat(),
                _deadline(conn, now),
            ),
        )
        return _serialize(_session_by_id(conn, session_id), now)


def record_activity(provider: str) -> dict[str, Any]:
    if provider not in PROVIDERS:
        raise ValueError("Unsupported provider")
    with _transaction() as (conn, now):
        row = _active_session(conn, provider)
        if row:
            conn.execute(
                "UPDATE cloud_sessions SET last_activity_at=?, expires_at=? WHERE id=?",
                (now.isoformat(), _deadline(conn, now), row["id"]),
            )
            return _serialize(_session_by_id(conn, row["id"]), now)
    # Let the transaction commit any expirations before returning a conflict.
    raise LookupError("No active session for this provider")


def end_session(provider: str, reason: str = "manual") -> dict[str, Any]:
    if provider not in PROVIDERS:
        raise ValueError("Unsupported provider")
    with _transaction() as (conn, now):
        row = _active_session(conn, provider)
        if row:
            conn.execute(
                "UPDATE cloud_sessions SET status='ended', ended_at=?, end_reason=? WHERE id=?",
                (now.isoformat(), reason, row["id"]),
            )
            return _serialize(_session_by_id(conn, row["id"]), now)
    raise LookupError("No active session for this provider")


def end_all_sessions() -> dict[str, Any]:
    with _transaction() as (conn, now):
        cursor = conn.execute(
            "UPDATE cloud_sessions SET status='ended', ended_at=?, end_reason='end_all' WHERE status='active'",
            (now.isoformat(),),
        )
        return {"ended_count": cursor.rowcount, "ended_at": now.isoformat()}
