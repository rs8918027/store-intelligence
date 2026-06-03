# System Design — Store Intelligence API

## Overview

Store Intelligence is an end-to-end CCTV analytics pipeline that:
1. **Detects** humans in video frames using YOLOv8 neural network
2. **Tracks** individual visitors across camera zones and time
3. **Emits structured events** (ENTRY, EXIT, ZONE_ENTER, ZONE_DWELL, etc.) in real-time
4. **Correlates** CCTV events with POS transaction data
5. **Serves** analytics via REST API (metrics, funnel, heatmap, anomalies)

**Target deployment:** Single Brigade Bangalore store; 5 CCTV cameras; ~2–3 min footage windows; SQLite persistence.

---

## Architecture

### High-Level Flow

```
CCTV Video Clips
       ↓
    [YOLOv8 Detection]  ← Frame-by-frame person detection @ 0.35 confidence
       ↓
    [Tracking & Geometry]  ← Foot-point projection to 2D store zones
       ↓
    [Event Emission]  ← ENTRY, ZONE_ENTER, ZONE_DWELL, BILLING_QUEUE_JOIN, etc.
       ↓
    [SQLite Events Table]
       ↓
    [FastAPI Intelligence Endpoints]  ← /metrics, /funnel, /heatmap, /anomalies
```

### Component Breakdown

#### 1. **Detection Pipeline** (`pipeline/`)

| Module | Responsibility |
|--------|-----------------|
| `video_processor.py` | Opens CCTV MP4, runs YOLOv8 per-frame, maintains `TrackState` |
| `track_state.py` | Persistent track state per frame (velocity, footprint, confidence) |
| `geometry.py` | Zone membership via `point_in_polygon()` + foot-point projection |
| `schema.py` | `StoreEvent` Pydantic model (8 event types, metadata) |
| `time_utils.py` | Frame index → ISO-8601 UTC timestamp (handles IST offset) |
| `postprocess.py` | POS correlation → `BILLING_QUEUE_ABANDON` events |

**Key design decisions:**
- **Per-frame stride sampling** (default `--frame-stride 3`): Process 1 in 3 frames → ~10 FPS effective @ 30 fps input
- **Foot-point projection**: Use `(bbox_x, bbox_y2)` as visitor location (assumes foot below bounding box)
- **Staff detection**: Heuristic on clothing brightness (uniform/black shirt → staff)
- **Visitor ID scheme**: `VIS_` prefix + 6-digit hex (random, stable across tracks)

#### 2. **Fast API Service** (`app/`)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/events/ingest` | POST | Batch ingest detection events (≤500/batch) → SQLite dedup |
| `/stores/{store_id}/metrics` | GET | Visitor count, conversion rate, dwell-by-zone, queue depth, abandon rate |
| `/stores/{store_id}/funnel` | GET | ENTRY → ZONE_VISIT → BILLING → PURCHASED funnel stages |
| `/stores/{store_id}/heatmap` | GET | Zone visit frequency + dwell intensity |
| `/stores/{store_id}/anomalies` | GET | STALE_FEED, QUEUE_SPIKE, DEAD_ZONE, CONVERSION_DROP |
| `/health` | GET | System status (ok/degraded/unavailable) |

**Data flow:**
```
FastAPI Request
    ↓ (with X-Trace-Id middleware)
[store_id resolution via layout aliases]
    ↓
SQLite queries on indexed tables
    ↓
[Session reconstruction from events]
    ↓
[Metrics computation: funnel stages, zone dwell, POS correlation]
    ↓
Response (JSON/HTTP 503 on DB unavailable)
```

#### 3. **Persistence Layer** (`app/db.py`)

**Schema:**

```sql
CREATE TABLE events (
  event_id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL,
  camera_id TEXT NOT NULL,
  visitor_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  timestamp TEXT NOT NULL,         -- ISO-8601 UTC
  zone_id TEXT,
  dwell_ms INTEGER,
  is_staff INTEGER,
  confidence REAL,
  metadata_json TEXT               -- { queue_depth, sku_zone, session_seq }
);
CREATE INDEX idx_events_store_ts ON events(store_id, timestamp);
CREATE INDEX idx_events_visitor ON events(visitor_id);

CREATE TABLE pos_transactions (
  transaction_id TEXT PRIMARY KEY,
  store_id TEXT NOT NULL,
  timestamp TEXT NOT NULL,         -- ISO-8601 UTC
  basket_value_inr REAL NOT NULL
);
CREATE INDEX idx_pos_store_ts ON pos_transactions(store_id, timestamp);
```

**Why SQLite:**
- Single-node, edge-deployable (no external DB)
- Sufficient for ~250–500 events per store per session
- ACID guarantees (no duplicate events)
- Index performance adequate for metrics queries

#### 4. **Analytics Engines** (`app/metrics.py`, `anomalies.py`, etc.)

**Session building** (`app/sessions.py`):
- Groups `ENTRY` → `EXIT` pairs into logical visitor sessions
- Detects `abandoned_queue` flag if `BILLING_QUEUE_JOIN` without subsequent purchase

**Metrics** (`app/metrics.py`):
- **Conversion rate** = (count of visitors → POS within ±5 min window) / unique_visitors
- **Funnel** = [ENTRY] → [any ZONE_ENTER] → [BILLING_QUEUE_JOIN] → [PURCHASED]
- **Heatmap** = zone visit frequency + average dwell per zone
- **Queue depth** = last observed `metadata.queue_depth` from events

**Anomalies** (`app/anomalies.py`):
- **STALE_FEED**: No events > 10 min old
- **BILLING_QUEUE_SPIKE**: Queue depth ≥ 3 (or ≥ 5 critical)
- **DEAD_ZONE**: No `ZONE_ENTER` in 30 min (scaled for short clips)
- **CONVERSION_DROP**: Rate < 7.5% (vs 15% baseline)

---

## Event Types & Lifecycle

### Emitted Events (8 types)

| Event Type | Trigger | Zone | Metadata |
|------------|---------|------|----------|
| `ENTRY` | Person crosses entrance boundary | "ENTRY_*" | — |
| `EXIT` | Person crosses exit boundary | "EXIT_*" | — |
| `ZONE_ENTER` | Foot enters SKU/billing zone | Any zone | `sku_zone` |
| `ZONE_EXIT` | Foot leaves zone | Any zone | — |
| `ZONE_DWELL` | Sustained presence (30 frame intervals) | Zone | `dwell_ms` |
| `BILLING_QUEUE_JOIN` | Detected in queue zone | "BILLING_QUEUE" | `queue_depth` |
| `BILLING_QUEUE_ABANDON` | Queue exit + no POS within ±5 min | "BILLING_QUEUE" | — |
| `REENTRY` | Visitor returns after exit | "ENTRY_*" | `session_seq` |

### Session Example

```
Frame 10:  ENTRY (visitor VIS_abc123, ENTRY_MAIN)
Frame 20:  ZONE_ENTER (zone SKU_COSMETICS, session_seq=1)
Frame 50:  ZONE_DWELL (900 ms)
Frame 100: ZONE_EXIT (SKU_COSMETICS)
Frame 150: ZONE_ENTER (zone BILLING_QUEUE)
Frame 160: BILLING_QUEUE_JOIN (queue_depth=2)
Frame 200: EXIT (ENTRY_MAIN) ← No POS in [±5 min] → BILLING_QUEUE_ABANDON injected
```

---

## Timeline Handling

### UTC Timestamp Convention

All timestamps are **ISO-8601 UTC** (e.g., `2026-04-10T14:40:25Z`).

**Conversion:**
```
Frame index 150 on CAM_1 (30 fps, clip_start_local = 2026-04-10T20:08:30)
  IST offset: +5:30
  UTC start = 2026-04-10T14:38:30Z
  Frame time = 14:38:30Z + (150 frames / 30 fps) = 14:38:30Z + 5s = 14:38:35Z
```

Implemented in `pipeline/time_utils.py:frame_to_utc()`.

---

## POS Correlation

### Conversion Detection

For each `BILLING_QUEUE_JOIN` event at timestamp $t_{queue}$:
1. Find all POS transactions within time window: $[t_{queue}, t_{queue} + 300\text{s}]$
2. If visitor with matching session was in BILLING zone during that window → **CONVERTED**
3. Else → **ABANDONED** (if visitor exits BILLING_QUEUE without POS)

**Rationale:**
- 5-minute window accounts for payment processing delay + clock skew
- Assumes visitor lingers in queue zone until transaction completes

**Data flow:**
```
POS CSV → pipeline/postprocess.py → inject BILLING_QUEUE_ABANDON → events.jsonl
events.jsonl → API seeding → SQLite
API /metrics endpoint → count_conversions() → correlates visitor_id with POS timestamp
```

---

## Error Handling & Resilience

### Database Unavailable
- Middleware returns **HTTP 503** with `{ "error": "Database unavailable", "trace_id": "..." }`
- All endpoints guarded by `if not _db_available` check

### Duplicate Event Ingestion
- `event_id` PRIMARY KEY → upsert ignored (counted in `IngestResponse.duplicates`)
- **No rollback on batch ingest** — partial success accepted

### Stale Timestamps
- Detected via anomaly: `now - last_event_timestamp > 600s` → `STALE_FEED` warning
- Not auto-corrected (manual intervention required)

### Malformed JSON
- FastAPI automatic validation → **HTTP 422** with field errors
- Oversized batches (>500 events) → **HTTP 422**

---

## Deployment

### Docker Composition (`docker-compose.yml`)

```yaml
services:
  api:
    build: .               # Builds from Dockerfile (Python 3.11 + deps)
    ports:
      - "8000:8000"       # Expose FastAPI
    environment:
      DATA_DIR: /app/data
      DATABASE_URL: /app/data/store.db
      STALE_FEED_SECONDS: 600
    volumes:
      - ./data:/app/data   # Mounted for event persistence
      - ./config:/app/config:ro
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]
      interval: 10s
      timeout: 5s
      retries: 3
```

**Startup sequence:**
1. Python image + `requirements-api.txt` installed
2. FastAPI lifespan event: init SQLite, seed from `events.jsonl`
3. Health check passes → container ready

**Scaling considerations:**
- Single store, single container (SQLite not suitable for multi-container)
- For multi-store: horizontal scaling requires shared PostgreSQL

---

## Testing Strategy

| Level | Coverage | Tool |
|-------|----------|------|
| **Unit** | `test_anomalies.py`, `test_metrics.py` | pytest |
| **Integration** | `test_pipeline.py` → full detection + events | pytest + sample MP4 |
| **API** | Manual POST /events/ingest + GET endpoints | curl/Postman |
| **E2E** | Docker container → CCTV data → API response | manual run script |

**Test data:**
- Sample MP4 clips in `data/camera_samples/`
- Pre-computed `sample_events.jsonl` for regression

---

## Constraints & Assumptions

| Item | Assumption | Rationale |
|------|------------|-----------|
| **Store layout** | Fixed zones in `store_layout.json` (not dynamic) | Manual setup per store; reduces complexity |
| **Camera calibration** | Homography not used; simple 2D polygon zones | Acceptable for zone-level (not pixel-precise) tracking |
| **Staff detection** | Heuristic on clothing brightness | No metadata on uniforms; reasonable proxy |
| **Queue depth** | Inferred from tracking; not LIFO order | Preserves visitor identity; acceptable for depth estimate |
| **POS window** | Fixed 5 minutes post-queue-exit | Tunable; default balances clock skew + payment delay |
| **Video frame rate** | Assumed 30 FPS; stride-sampled | Configurable; 3-frame stride → ~10 FPS effective |
| **SQLite limits** | Single store, ~250–500 events/session | Sufficient for Purplle 2–3 min clip; scale with PostgreSQL if needed |

---

## Future Improvements

1. **Hotspot refinement**: Temporal clustering of dwell points (not just zone-level aggregation)
2. **Queue ordering**: Detect queue priority/FIFO violations via track clustering
3. **Repeat visitor detection**: Cross-session visitor re-identification via feature embedding
4. **Crowd counting**: Background subtraction + blob tracking for dense scenes
5. **Multi-store federation**: PostgreSQL backend + distributed timescale for chain ops
6. **Video reprocessing**: Versioned model + re-inference on new YOLOv8 releases

---

## References

- **YOLOv8 docs:** https://docs.ultralytics.com/
- **FastAPI:** https://fastapi.tiangolo.com/
- **SQLite:** https://www.sqlite.org/index.html
- **Pydantic:** https://docs.pydantic.dev/
