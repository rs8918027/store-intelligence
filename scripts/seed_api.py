#!/usr/bin/env python3
"""Load events.jsonl and POS into the API database."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import POS_PATH
from app.db import get_conn, init_db
from app.ingestion import ingest_batch, load_pos_csv


def main() -> None:
    init_db()
    events_path = ROOT / "data" / "events.jsonl"
    with get_conn() as conn:
        if POS_PATH.exists():
            print(f"POS rows: {load_pos_csv(conn, POS_PATH)}")
        if events_path.exists():
            events = [
                json.loads(line)
                for line in events_path.read_text().splitlines()
                if line.strip()
            ]
            r = ingest_batch(conn, events)
            print(f"Events: accepted={r.accepted} dup={r.duplicates} rej={r.rejected}")


if __name__ == "__main__":
    main()
