#!/usr/bin/env python3
"""Validate events.jsonl against the challenge schema."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.schema import StoreEvent

REQUIRED_TYPES = {
    "ENTRY",
    "EXIT",
    "ZONE_ENTER",
    "ZONE_EXIT",
    "ZONE_DWELL",
    "BILLING_QUEUE_JOIN",
    "BILLING_QUEUE_ABANDON",
    "REENTRY",
}


def main() -> None:
    path = ROOT / "data" / "events.jsonl"
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
    ids: set[str] = set()
    types: dict[str, int] = {}
    staff = 0
    for i, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        ev = StoreEvent.model_validate_json(line)
        if ev.event_id in ids:
            print(f"DUPLICATE event_id line {i}: {ev.event_id}")
            sys.exit(1)
        ids.add(ev.event_id)
        types[ev.event_type] = types.get(ev.event_type, 0) + 1
        if ev.is_staff:
            staff += 1
    print(f"OK: {len(ids)} events, {staff} staff-flagged")
    print("Types:", types)
    missing = REQUIRED_TYPES - set(types)
    if missing:
        print("Note: no events yet for:", ", ".join(sorted(missing)))


if __name__ == "__main__":
    main()
