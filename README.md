# Store Intelligence — Purplle Tech Challenge 2026

End-to-end pipeline: CCTV footage → structured events → Store Intelligence API.

## Step 1 — Deadline (action required)

1. Open your **dataset download confirmation email** from Purplle.
2. Note the timestamp — your **48-hour submission window** starts there.
3. Fill in `docs/PROJECT_TRACKER.md` with your exact submit-by time.
4. Save the **reviewer GitHub handle** from the challenge email for the private repo invite.

Until you confirm the deadline, treat **Parts A + B** (detection + API) as the critical path.

## Dataset locations

Raw assets live one level up:

```
../CCTV Footage/          # CAM 1–5.mp4
../Brigade_Bangalore_10_April_26 (1)bc6219c.csv
../Brigade Road - Store layoutc5f5d56.xlsx
```

## Progress

| Doc | Purpose |
|-----|---------|
| [docs/PROJECT_TRACKER.md](./docs/PROJECT_TRACKER.md) | Step checklist + deadline |
| [docs/CAMERA_MAP.md](./docs/CAMERA_MAP.md) | Camera roles (Step 2 — done) |
| [config/video_metadata.json](./config/video_metadata.json) | Per-clip technical specs |

## Repo layout (planned)

```
store-intelligence/
├── pipeline/       # detection + event emission
├── app/            # FastAPI intelligence API
├── tests/
├── docs/
├── config/
└── docker-compose.yml
```

## Quick look at cameras

Sample frames extracted for mapping:

```bash
open data/camera_samples/
```

## Data files (Steps 3–5)

| File | Description |
|------|-------------|
| `config/store_layout.json` | Zones, cameras, entry line, conversion rules |
| `config/timestamp_alignment.json` | Per-clip start times from CCTV OSD (frame 0) |
| `data/pos_transactions.csv` | 24 orders, challenge schema (UTC timestamps) |
| `data/pos_transactions_video_window.csv` | POS orders during ~20:08–20:12 footage window |
| `data/sample_events.jsonl` | Example events for schema validation |
| `scripts/normalize_pos.py` | Rebuild POS CSV from parent CSV |

```bash
# Regenerate POS
python3 scripts/normalize_pos.py --video-window

# Frame → UTC timestamp (example: entry cam, frame 900)
python3 -c "from pipeline.time_utils import frame_to_utc; print(frame_to_utc('CAM_ENTRY_01', 900))"
```

## Step 6 — Detection pipeline

**Stack:** YOLOv8n + ByteTrack (Ultralytics), zone polygons from `store_layout.json`.

```bash
cd store-intelligence
./pipeline/run.sh                    # all cameras, stride 5
# or
.venv/bin/python3 pipeline/run_pipeline.py --camera CAM_ENTRY_01 --frame-stride 3

# Validate output
python3 scripts/validate_events.py data/events.jsonl
```

**Output:** `data/events.jsonl` (ENTRY/EXIT, zone dwell, billing queue, staff heuristic).

| Flag | Meaning |
|------|---------|
| `--frame-stride N` | Process every Nth frame (default 3; 5 is faster) |
| `--camera CAM_ENTRY_01` | Single camera |
| `--device cuda` | GPU if available |
| `--skip-abandon` | Skip POS-correlated abandon events |

## Step 7–8 — API + Docker

```bash
# Local API (seeds events.jsonl + POS on startup)
cd store-intelligence
.venv/bin/pip install -r requirements-api.txt
.venv/bin/python scripts/seed_api.py
.venv/bin/uvicorn app.main:app --reload --port 8000

# Or Docker
docker compose up --build
```

| Endpoint | Example |
|----------|---------|
| Ingest | `POST /events/ingest` |
| Metrics | `GET /stores/ST1008/metrics` or `/stores/STORE_BLR_002/metrics` |
| Funnel | `GET /stores/ST1008/funnel` |
| Heatmap | `GET /stores/ST1008/heatmap` |
| Anomalies | `GET /stores/ST1008/anomalies` |
| Health | `GET /health` |

```bash
curl http://localhost:8000/stores/STORE_BLR_002/metrics
pytest tests/ -q
```

## Part E — Live Dashboard (Bonus +10 points)

Real-time streaming dashboard showing metrics update as events flow in from the detection pipeline. Proves pipeline ↔ API connection is genuine (not just batch-processed).

**Start API first:**
```bash
docker compose up
# Wait for health check to pass (green ✓)
```

**In another terminal, run the dashboard:**
```bash
cd store-intelligence
.venv/bin/python app/dashboard.py --events-file data/events.jsonl
```

**What you'll see:**
- 📊 Real-time store metrics (visitors, conversion rate, purchases, queue depth)
- ⏱️ Zone dwell times updating live
- 🔗 Conversion funnel with drop-off % by stage
- ⚠️ Active anomalies (queue spikes, stale feeds, conversion drops)
- 📈 Ingestion stats (events streamed, batches sent)

**Customization:**
```bash
# Faster streaming
.venv/bin/python app/dashboard.py --batch-size 5 --delay 1.0

# Different store
.venv/bin/python app/dashboard.py --store-id STORE_BLR_002

# Different API
.venv/bin/python app/dashboard.py --api-url http://192.168.1.100:8000
```

The dashboard streams events in configurable batches, queries the API for metrics, and updates the live display every second. This demonstrates:
- ✅ Pipeline generates structured events
- ✅ API accepts real-time event batches (no 5xx errors)
- ✅ Metrics compute correctly and update live
- ✅ Anomalies detect and display in real-time

## Next step

**Step 9:** Write `docs/DESIGN.md` and `docs/CHOICES.md` (required for submission).

