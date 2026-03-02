"""SQLite storage: metrics_raw, metrics_norm, ticket_map."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from oxi_mcp.config import get_db_path


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Return a connection; db_path=None uses config default (may be :memory:)."""
    path = db_path or get_db_path()
    conn = sqlite3.connect(str(path) if path != Path(":memory:") else ":memory:")
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create tables if they do not exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS metrics_raw (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_id TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            payload_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS metrics_norm (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_id TEXT NOT NULL,
            period_start TEXT NOT NULL,
            period_end TEXT NOT NULL,
            hang_rate REAL NOT NULL,
            unit TEXT NOT NULL,
            dimensions_json TEXT,
            sample_count INTEGER,
            fetched_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_metrics_norm_app_period ON metrics_norm(app_id, period_end);
        CREATE INDEX IF NOT EXISTS idx_metrics_norm_app_fetched ON metrics_norm(app_id, fetched_at);
        CREATE TABLE IF NOT EXISTS ticket_map (
            dedupe_key TEXT PRIMARY KEY,
            jira_key TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            last_hang_rate REAL,
            last_period TEXT
        );
    """)
    conn.commit()


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Ensure schema exists (idempotent)."""
    init_schema(conn)


def save_metrics_raw(conn: sqlite3.Connection, app_id: str, fetched_at: str, payload_json: str) -> int:
    """Insert one metrics_raw row; return row id."""
    cur = conn.execute(
        "INSERT INTO metrics_raw (app_id, fetched_at, payload_json) VALUES (?, ?, ?)",
        (app_id, fetched_at, payload_json),
    )
    conn.commit()
    return cur.lastrowid or 0


def get_latest_metrics_norm(conn: sqlite3.Connection, app_id: str, limit: int = 1000) -> list[dict[str, Any]]:
    """Return latest normalized metrics for app_id (by fetched_at desc)."""
    cur = conn.execute(
        """SELECT app_id, period_start, period_end, hang_rate, unit, dimensions_json, sample_count, fetched_at
           FROM metrics_norm WHERE app_id = ? ORDER BY fetched_at DESC LIMIT ?""",
        (app_id, limit),
    )
    return [dict(row) for row in cur.fetchall()]


def save_metrics_norm(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> int:
    """Insert normalized rows into metrics_norm. Each dict: app_id, period_start, period_end, hang_rate, unit, dimensions_json, sample_count, fetched_at."""
    count = 0
    for r in rows:
        conn.execute(
            """INSERT INTO metrics_norm (app_id, period_start, period_end, hang_rate, unit, dimensions_json, sample_count, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                r["app_id"],
                r["period_start"],
                r["period_end"],
                r["hang_rate"],
                r["unit"],
                r.get("dimensions_json"),
                r.get("sample_count"),
                r["fetched_at"],
            ),
        )
        count += 1
    conn.commit()
    return count


def upsert_ticket_map(
    conn: sqlite3.Connection,
    dedupe_key: str,
    jira_key: str,
    last_seen_at: str,
    last_hang_rate: float | None = None,
    last_period: str | None = None,
) -> None:
    """Insert or update ticket_map. created_at set on insert only."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    existing = conn.execute("SELECT 1 FROM ticket_map WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
    if existing:
        conn.execute(
            """UPDATE ticket_map SET jira_key = ?, last_seen_at = ?, last_hang_rate = ?, last_period = ?
               WHERE dedupe_key = ?""",
            (jira_key, last_seen_at, last_hang_rate, last_period, dedupe_key),
        )
    else:
        conn.execute(
            """INSERT INTO ticket_map (dedupe_key, jira_key, created_at, last_seen_at, last_hang_rate, last_period)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (dedupe_key, jira_key, now, last_seen_at, last_hang_rate, last_period),
        )
    conn.commit()


def get_ticket_map_jira_key(conn: sqlite3.Connection, dedupe_key: str) -> str | None:
    """Return jira_key for dedupe_key if exists."""
    cur = conn.execute("SELECT jira_key FROM ticket_map WHERE dedupe_key = ?", (dedupe_key,))
    row = cur.fetchone()
    return row["jira_key"] if row else None
