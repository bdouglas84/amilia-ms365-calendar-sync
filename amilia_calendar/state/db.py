"""SQLite state management for the sync tool."""

import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Optional

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sync_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    composite_key       TEXT NOT NULL UNIQUE,
    reservation_type    TEXT NOT NULL,
    amilia_source_id    TEXT,
    amilia_start        TEXT NOT NULL,
    graph_event_id      TEXT UNIQUE,
    content_hash        TEXT NOT NULL,
    is_cancelled        INTEGER NOT NULL DEFAULT 0,
    is_deleted_in_graph INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    last_synced_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_composite_key ON sync_events(composite_key);
CREATE INDEX IF NOT EXISTS idx_graph_event_id ON sync_events(graph_event_id);
CREATE INDEX IF NOT EXISTS idx_amilia_start ON sync_events(amilia_start);

CREATE TABLE IF NOT EXISTS sync_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_mode        TEXT NOT NULL,
    dry_run         INTEGER NOT NULL DEFAULT 0,
    window_start    TEXT NOT NULL,
    window_end      TEXT NOT NULL,
    started_at      TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at    TEXT,
    status          TEXT,
    created_count   INTEGER DEFAULT 0,
    updated_count   INTEGER DEFAULT 0,
    deleted_count   INTEGER DEFAULT 0,
    skipped_count   INTEGER DEFAULT 0,
    error_message   TEXT
);
"""


@dataclass
class SyncEvent:
    composite_key: str
    reservation_type: str
    amilia_source_id: Optional[str]
    amilia_start: str
    content_hash: str
    graph_event_id: Optional[str] = None
    is_cancelled: bool = False
    is_deleted_in_graph: bool = False


@dataclass
class RunSummary:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    skipped: int = 0


def init_db(db_path: Path) -> None:
    """Create tables if they don't exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
    logger.debug("Database initialized at %s", db_path)


@contextmanager
def get_conn(db_path: Path) -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── sync_events CRUD ─────────────────────────────────────────────────────────

def get_event(conn: sqlite3.Connection, composite_key: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM sync_events WHERE composite_key = ?", (composite_key,)
    ).fetchone()


def insert_event(conn: sqlite3.Connection, event: SyncEvent) -> None:
    conn.execute(
        """
        INSERT INTO sync_events
            (composite_key, reservation_type, amilia_source_id, amilia_start,
             graph_event_id, content_hash, is_cancelled, is_deleted_in_graph)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event.composite_key,
            event.reservation_type,
            event.amilia_source_id,
            event.amilia_start,
            event.graph_event_id,
            event.content_hash,
            int(event.is_cancelled),
            int(event.is_deleted_in_graph),
        ),
    )


def update_event(conn: sqlite3.Connection, event: SyncEvent) -> None:
    conn.execute(
        """
        UPDATE sync_events
        SET graph_event_id      = ?,
            content_hash        = ?,
            is_cancelled        = ?,
            is_deleted_in_graph = ?,
            last_synced_at      = datetime('now')
        WHERE composite_key = ?
        """,
        (
            event.graph_event_id,
            event.content_hash,
            int(event.is_cancelled),
            int(event.is_deleted_in_graph),
            event.composite_key,
        ),
    )


def mark_deleted_in_graph(conn: sqlite3.Connection, composite_key: str) -> None:
    conn.execute(
        """
        UPDATE sync_events
        SET is_deleted_in_graph = 1, last_synced_at = datetime('now')
        WHERE composite_key = ?
        """,
        (composite_key,),
    )


def get_all_active_keys(conn: sqlite3.Connection) -> set[str]:
    """Return composite keys for all events not yet deleted from Graph."""
    rows = conn.execute(
        "SELECT composite_key FROM sync_events WHERE is_deleted_in_graph = 0"
    ).fetchall()
    return {row["composite_key"] for row in rows}


# ── sync_runs ────────────────────────────────────────────────────────────────

def start_run(
    conn: sqlite3.Connection,
    run_mode: str,
    dry_run: bool,
    window_start: str,
    window_end: str,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO sync_runs (run_mode, dry_run, window_start, window_end)
        VALUES (?, ?, ?, ?)
        """,
        (run_mode, int(dry_run), window_start, window_end),
    )
    return cur.lastrowid  # type: ignore[return-value]


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    summary: RunSummary,
    status: str,
    error_message: Optional[str] = None,
) -> None:
    conn.execute(
        """
        UPDATE sync_runs
        SET completed_at  = datetime('now'),
            status        = ?,
            created_count = ?,
            updated_count = ?,
            deleted_count = ?,
            skipped_count = ?,
            error_message = ?
        WHERE id = ?
        """,
        (
            status,
            summary.created,
            summary.updated,
            summary.deleted,
            summary.skipped,
            error_message,
            run_id,
        ),
    )
