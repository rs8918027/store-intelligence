"""FastAPI Store Intelligence API."""

from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.anomalies import compute_anomalies
from app.config import DB_PATH, POS_PATH, load_layout, resolve_store_id
from app.db import get_conn, init_db
from app.funnel import compute_funnel
from app.health import compute_health
from app.heatmap import compute_heatmap
from app.ingestion import ingest_batch, load_pos_csv
from app.metrics import compute_metrics
from app.models import ErrorResponse, IngestResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("store_intelligence")

_db_available = True


def _seed_from_jsonl() -> None:
    import os

    if os.environ.get("SKIP_EVENT_SEED") == "1":
        return
    path = Path(__file__).resolve().parents[1] / "data" / "events.jsonl"
    if not path.exists():
        return
    with get_conn() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        if existing > 0:
            return
        events = []
        for line in path.read_text().splitlines():
            if line.strip():
                events.append(json.loads(line))
        if events:
            ingest_batch(conn, events)
            logger.info("Seeded %d events from events.jsonl", len(events))


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _db_available
    try:
        init_db(DB_PATH)
        with get_conn() as conn:
            if POS_PATH.exists():
                n = load_pos_csv(conn, POS_PATH)
                logger.info("Loaded %d POS transactions", n)
        _seed_from_jsonl()
        _db_available = True
    except Exception as e:
        logger.error("DB init failed: %s", e)
        _db_available = False
    yield


app = FastAPI(title="Store Intelligence API", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4()))
    request.state.trace_id = trace_id
    start = time.perf_counter()
    response: Response = await call_next(request)
    latency_ms = int((time.perf_counter() - start) * 1000)
    store_id = request.path_params.get("id", "-")
    event_count = getattr(request.state, "event_count", "-")
    logger.info(
        json.dumps(
            {
                "trace_id": trace_id,
                "store_id": store_id,
                "endpoint": request.url.path,
                "method": request.method,
                "latency_ms": latency_ms,
                "event_count": event_count,
                "status_code": response.status_code,
            }
        )
    )
    response.headers["X-Trace-Id"] = trace_id
    return response


def _db_error_response(trace_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content=ErrorResponse(
            error="Database unavailable",
            trace_id=trace_id,
        ).model_dump(),
    )


@app.post("/events/ingest", response_model=IngestResponse)
async def ingest_events(request: Request):
    trace_id = request.state.trace_id
    if not _db_available:
        return _db_error_response(trace_id)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON"})
    raw_events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(raw_events, list):
        return JSONResponse(status_code=422, content={"error": "events must be a list"})
    if len(raw_events) > 500:
        return JSONResponse(status_code=422, content={"error": "max 500 events per batch"})
    request.state.event_count = len(raw_events)
    try:
        with get_conn() as conn:
            result = ingest_batch(conn, raw_events)
        return result
    except Exception:
        logger.exception("ingest failed")
        return _db_error_response(trace_id)


@app.get("/stores/{store_id}/metrics")
async def get_metrics(store_id: str, request: Request):
    if not _db_available:
        return _db_error_response(request.state.trace_id)
    layout = load_layout()
    sid = resolve_store_id(store_id, layout)
    with get_conn() as conn:
        return compute_metrics(conn, sid)


@app.get("/stores/{store_id}/funnel")
async def get_funnel(store_id: str, request: Request):
    if not _db_available:
        return _db_error_response(request.state.trace_id)
    layout = load_layout()
    sid = resolve_store_id(store_id, layout)
    with get_conn() as conn:
        return compute_funnel(conn, sid)


@app.get("/stores/{store_id}/heatmap")
async def get_heatmap(store_id: str, request: Request):
    if not _db_available:
        return _db_error_response(request.state.trace_id)
    layout = load_layout()
    sid = resolve_store_id(store_id, layout)
    with get_conn() as conn:
        return compute_heatmap(conn, sid)


@app.get("/stores/{store_id}/anomalies")
async def get_anomalies(store_id: str, request: Request):
    if not _db_available:
        return _db_error_response(request.state.trace_id)
    layout = load_layout()
    sid = resolve_store_id(store_id, layout)
    with get_conn() as conn:
        return compute_anomalies(conn, sid)


@app.get("/health")
async def health(request: Request):
    if not _db_available:
        return _db_error_response(request.state.trace_id)
    with get_conn() as conn:
        return compute_health(conn)
