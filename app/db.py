"""SQLite persistence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator, Optional

from app.config import DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    camera_id TEXT NOT NULL,
    visitor_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    zone_id TEXT,
    dwell_ms INTEGER NOT NULL DEFAULT 0,
    is_staff INTEGER NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_store_ts ON events(store_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_events_visitor ON events(visitor_id);

CREATE TABLE IF NOT EXISTS pos_transactions (
    transaction_id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    basket_value_inr REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pos_store_ts ON pos_transactions(store_id, timestamp);
"""


def init_db(path: Optional[Path] = None) -> None:
    p = path or DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(p) as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


@contextmanager
def get_conn(path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    p = path or DB_PATH
    init_db(p)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def row_to_event(row: sqlite3.Row) -> dict[str, Any]:
    meta = json.loads(row["metadata_json"] or "{}")
    return {
        "event_id": row["event_id"],
        "store_id": row["store_id"],
        "camera_id": row["camera_id"],
        "visitor_id": row["visitor_id"],
        "event_type": row["event_type"],
        "timestamp": row["timestamp"],
        "zone_id": row["zone_id"],
        "dwell_ms": row["dwell_ms"],
        "is_staff": bool(row["is_staff"]),
        "confidence": row["confidence"],
        "metadata": meta,
    }
