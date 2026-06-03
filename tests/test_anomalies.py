# PROMPT: Generate tests for anomaly detection and partial ingest failures.
# CHANGES MADE: Added malformed event rejection test; heatmap confidence LOW
# for small session counts; removed duplicate ingest test.

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import init_db
from app.main import app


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


def test_ingest_partial_reject(client):
    payload = {
        "events": [
            {
                "event_id": "ok1",
                "store_id": "ST1008",
                "camera_id": "CAM_ENTRY_01",
                "visitor_id": "VIS_x",
                "event_type": "ENTRY",
                "timestamp": "2026-04-10T12:00:00Z",
                "zone_id": None,
                "dwell_ms": 0,
                "is_staff": False,
                "confidence": 0.8,
                "metadata": {"session_seq": 1},
            },
            {"bad": "data"},
        ]
    }
    r = client.post("/events/ingest", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["accepted"] == 1
    assert body["rejected"] == 1


def test_heatmap_low_confidence(client):
    r = client.get("/stores/ST1008/heatmap")
    assert r.status_code == 200
    assert r.json()["data_confidence"] == "LOW"


def test_anomalies_list(client):
    r = client.get("/stores/ST1008/anomalies")
    assert r.status_code == 200
    assert "anomalies" in r.json()
