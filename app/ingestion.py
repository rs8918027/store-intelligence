"""Event ingest with idempotency."""

from __future__ import annotations

import json
import sqlite3
from typing import List, Tuple

from pydantic import ValidationError

from app.models import IngestError, IngestResponse
from pipeline.schema import StoreEvent


def ingest_batch(conn: sqlite3.Connection, events: List[dict]) -> IngestResponse:
    accepted = duplicates = rejected = 0
    errors: List[IngestError] = []

    for idx, raw in enumerate(events):
        try:
            ev = StoreEvent.model_validate(raw) if isinstance(raw, dict) else raw
            if not isinstance(ev, StoreEvent):
                ev = StoreEvent.model_validate(raw)
        except ValidationError as e:
            rejected += 1
            errors.append(IngestError(index=idx, message=str(e)))
            continue

        cur = conn.execute(
            "SELECT 1 FROM events WHERE event_id = ?", (ev.event_id,)
        ).fetchone()
        if cur:
            duplicates += 1
            continue

        try:
            conn.execute(
                """
                INSERT INTO events (
                    event_id, store_id, camera_id, visitor_id, event_type,
                    timestamp, zone_id, dwell_ms, is_staff, confidence, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.event_id,
                    ev.store_id,
                    ev.camera_id,
                    ev.visitor_id,
                    ev.event_type,
                    ev.timestamp,
                    ev.zone_id,
                    ev.dwell_ms,
                    int(ev.is_staff),
                    ev.confidence,
                    ev.metadata.model_dump_json(),
                ),
            )
            accepted += 1
        except sqlite3.Error as e:
            rejected += 1
            errors.append(
                IngestError(index=idx, event_id=ev.event_id, message=str(e))
            )

    return IngestResponse(
        accepted=accepted,
        duplicates=duplicates,
        rejected=rejected,
        errors=errors,
    )


def load_pos_csv(conn: sqlite3.Connection, path) -> int:
    import csv

    count = 0
    with path.open() as f:
        for row in csv.DictReader(f):
            try:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO pos_transactions
                    (transaction_id, store_id, timestamp, basket_value_inr)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        row["transaction_id"],
                        row["store_id"],
                        row["timestamp"],
                        float(row["basket_value_inr"]),
                    ),
                )
                count += 1
            except (KeyError, ValueError):
                continue
    return count
