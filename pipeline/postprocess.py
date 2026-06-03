"""Add BILLING_QUEUE_ABANDON events using POS correlation."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.schema import StoreEvent, new_event

ROOT = Path(__file__).resolve().parents[1]


def load_pos(path: Path) -> list[dict]:
    with path.open() as f:
        return list(csv.DictReader(f))


def add_abandon_events(
    events: list[StoreEvent],
    pos_path: Path,
    window_seconds: int = 300,
) -> "list[StoreEvent]":
    layout_path = ROOT / "config" / "store_layout.json"
    import json

    layout = json.loads(layout_path.read_text())
    store_id = layout["store_id"]
    window = timedelta(seconds=window_seconds)

    txns = []
    for row in load_pos(pos_path):
        if row["store_id"] != store_id:
            continue
        ts = datetime.strptime(row["timestamp"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        txns.append(ts)

    extra: list[StoreEvent] = []
    for ev in events:
        if ev.event_type != "ZONE_EXIT" or ev.zone_id not in ("BILLING", "BILLING_QUEUE"):
            continue
        if ev.is_staff:
            continue
        t_exit = datetime.strptime(ev.timestamp, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        converted = any(
            timedelta(0) <= (txn - t_exit) <= window for txn in txns
        )
        if not converted:
            extra.append(
                new_event(
                    store_id=ev.store_id,
                    camera_id=ev.camera_id,
                    visitor_id=ev.visitor_id,
                    event_type="BILLING_QUEUE_ABANDON",
                    timestamp=ev.timestamp,
                    zone_id=ev.zone_id,
                    is_staff=ev.is_staff,
                    confidence=ev.confidence,
                    session_seq=ev.metadata.session_seq + 1,
                )
            )
    return events + extra
