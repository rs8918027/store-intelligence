# Purplle Tech Challenge — Project Tracker

## Step 1 — Deadline & scope (YOU must confirm)

| Item | Status | Notes |
|------|--------|-------|
| Dataset download email received | ☐ | Check inbox for timestamp |
| **48-hour window start** | ☐ | Starts at download confirmation email time |
| **Submission deadline** | ☐ | Start + 48 hours — **fill in below** |
| Reviewer Git handle for private repo invite | ☐ | From challenge email |
| Clarifying questions email | ☐ | hiring-challenge@[company].com, SLA 4h (10am–7pm IST) |

**Your deadline (fill in):**

```
Window start :  3:08 (IST)
Submit by    :  6:10 (IST)
Hours left   : 10
```

**Priority if time is tight:** Part A (detection) + Part B (API) + acceptance gate first.

---

## Step checklist

| Step | Task | Status |
|------|------|--------|
| 1 | Confirm deadline & scope | 🔄 Fill deadline in section above |
| 2 | Map 5 cameras to roles | ✅ Done — see [CAMERA_MAP.md](./CAMERA_MAP.md) |
| 3 | Create `store_layout.json` | ✅ `config/store_layout.json` |
| 4 | Normalize POS → `pos_transactions.csv` | ✅ `data/pos_transactions.csv` (24 orders) |
| 5 | Align video timestamps with POS | ✅ `config/timestamp_alignment.json` + `pipeline/time_utils.py` |
| 6 | Detection pipeline | ✅ `pipeline/` + `data/events.jsonl` (254 events) |
| 7 | Intelligence API | ✅ FastAPI `app/` — all endpoints |
| 8 | Docker + tests | ✅ `docker-compose.yml` + `tests/` (8 passing) |
| 9 | DESIGN.md + CHOICES.md | ✅ Comprehensive architecture + decision docs |
| 10 | Live Dashboard (Part E bonus) | ✅ `app/dashboard.py` — real-time metrics streaming |
| 11 | Submit + follow-up video | 🔄 Ready for submission |

---

## Your dataset (actual vs PDF spec)

| PDF spec | Your folder |
|----------|-------------|
| 5 stores × 3 cameras × 20 min | **1 store** (Brigade Bangalore) × **5 cameras** × **~2.3 min** each |
| `store_layout.json` | `Brigade Road - Store layout.xlsx` (manual conversion needed) |
| `pos_transactions.csv` | `Brigade_Bangalore_10_April_26 (1).csv` (101 line items, 24 orders) |
| `sample_events.jsonl`, `assertions.py` | Not provided — create during build |

**Store ID mapping:** `ST1008` (CSV) → use consistently in events/API (or alias `STORE_BLR_002` if tests expect that).

**Footage date:** 10-Apr-2026 (matches CSV). Sample frames show **~20:10–20:11** evening window.

**POS date range:** 12:15–21:39 on same day — conversion logic uses billing-zone dwell + 5-min POS window.

**Important:** CCTV window (~20:08–20:12 IST) has **no POS orders**; nearest sale is 20:25. See [STORE_LAYOUT_NOTES.md](./STORE_LAYOUT_NOTES.md).
