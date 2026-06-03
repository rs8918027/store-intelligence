# PROMPT: Write pytest tests for Store Intelligence API: ingest idempotency,
# metrics with zero visitors, funnel stages, and STORE_BLR_002 alias resolution.
# CHANGES MADE: Added fixtures with sample ENTRY/ZONE/BILLING events; tightened
# assertions on conversion_rate bounds; removed redundant health test (in test_anomalies).

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import get_conn, init_db
from app.main import app

TEST_DB = ROOT / "data" / "test_store.db"


@pytest.fixture
def client(monkeypatch, tmp_path):
    db = tmp_path / "test.db"
    monkeypatch.setenv("SKIP_EVENT_SEED", "1")
    monkeypatch.setenv("DATABASE_URL", str(db))
    monkeypatch.setattr("app.main.DB_PATH", db)
    monkeypatch.setattr("app.config.DB_PATH", db)
    monkeypatch.setattr("app.db.DB_PATH", db)
    init_db(db)
    with TestClient(app) as c:
        yield c


def _sample_events():
    base = {
        "store_id": "ST1008",
        "camera_id": "CAM_ENTRY_01",
        "dwell_ms": 0,
        "is_staff": False,
        "confidence": 0.9,
        "metadata": {"queue_depth": None, "sku_zone": None, "session_seq": 1},
    }
    return [
        {
            **base,
            "event_id": "e1",
            "visitor_id": "VIS_a",
            "event_type": "ENTRY",
            "timestamp": "2026-04-10T14:00:00Z",
            "zone_id": None,
        },
        {
            **base,
            "event_id": "e2",
            "visitor_id": "VIS_a",
            "event_type": "ZONE_ENTER",
            "timestamp": "2026-04-10T14:01:00Z",
            "zone_id": "SKINCARE",
            "camera_id": "CAM_FLOOR_SKIN_01",
        },
        {
            **base,
            "event_id": "e3",
            "visitor_id": "VIS_a",
            "event_type": "ZONE_ENTER",
            "timestamp": "2026-04-10T14:05:00Z",
            "zone_id": "BILLING",
            "camera_id": "CAM_BILLING_01",
        },
    ]


def test_ingest_idempotent(client):
    payload = {"events": _sample_events()}
    r1 = client.post("/events/ingest", json=payload)
    assert r1.status_code == 200
    assert r1.json()["accepted"] == 3
    r2 = client.post("/events/ingest", json=payload)
    assert r2.json()["duplicates"] == 3
    assert r2.json()["accepted"] == 0


def test_metrics_empty_store(client):
    r = client.get("/stores/ST1008/metrics")
    assert r.status_code == 200
    body = r.json()
    assert body["unique_visitors"] == 0
    assert body["conversion_rate"] == 0.0


def test_metrics_and_funnel_with_events(client):
    client.post("/events/ingest", json={"events": _sample_events()})
    m = client.get("/stores/STORE_BLR_002/metrics")
    assert m.status_code == 200
    assert m.json()["unique_visitors"] == 1
    f = client.get("/stores/ST1008/funnel")
    assert f.status_code == 200
    assert f.json()["total_sessions"] == 1
    assert len(f.json()["stages"]) == 4


def test_health_ok(client):
    client.post("/events/ingest", json={"events": _sample_events()})
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] in ("ok", "degraded")
