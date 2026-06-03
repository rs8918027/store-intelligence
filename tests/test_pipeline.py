# PROMPT: Unit tests for session builder — REENTRY should not create double visitor count.
# CHANGES MADE: Added EXIT/REENTRY sequence test; import path via sys.path root.

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.sessions import build_sessions, unique_visitors


def test_reentry_single_unique_visitor():
    events = [
        {
            "store_id": "ST1008",
            "visitor_id": "VIS_1",
            "event_type": "ENTRY",
            "timestamp": "2026-04-10T10:00:00Z",
            "is_staff": False,
            "zone_id": None,
        },
        {
            "store_id": "ST1008",
            "visitor_id": "VIS_1",
            "event_type": "EXIT",
            "timestamp": "2026-04-10T10:30:00Z",
            "is_staff": False,
            "zone_id": None,
        },
        {
            "store_id": "ST1008",
            "visitor_id": "VIS_1",
            "event_type": "REENTRY",
            "timestamp": "2026-04-10T10:45:00Z",
            "is_staff": False,
            "zone_id": None,
        },
    ]
    sessions = build_sessions(events)
    assert unique_visitors(sessions) == 1
    assert len(sessions) == 2
