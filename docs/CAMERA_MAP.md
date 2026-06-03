# Camera Mapping — Brigade Bangalore (ST1008)

Mapped on **2026-06-03** from mid-frame samples in `data/camera_samples/`.

## Summary

| File | Camera ID (proposed) | Role | Primary use in pipeline |
|------|----------------------|------|-------------------------|
| CAM 1.mp4 | `CAM_FLOOR_SKIN_01` | Main floor — skincare wall | Zone dwell (skincare brands) |
| CAM 2.mp4 | `CAM_FLOOR_MAKEUP_01` | Main floor — makeup wall | Zone dwell (makeup brands) |
| CAM 3.mp4 | `CAM_ENTRY_01` | Store entrance / threshold | **ENTRY**, **EXIT**, **REENTRY** |
| CAM 4.mp4 | `CAM_BACKOFFICE_01` | Staff back-office / storage | Staff detection only — **exclude from customer metrics** |
| CAM 5.mp4 | `CAM_BILLING_01` | Checkout / billing counter | **BILLING_QUEUE_***, queue depth, conversion proxy |

## Technical metadata

| Camera | Resolution | FPS | Frames | Duration |
|--------|------------|-----|--------|----------|
| CAM 1 | 1920×1080 | 30 | 4193 | ~2.3 min |
| CAM 2 | 1920×1080 | 30 | 3774 | ~2.1 min |
| CAM 3 | 1920×1080 | 30 | 4436 | ~2.5 min |
| CAM 4 | 1920×1080 | 25 | 3647 | ~2.4 min |
| CAM 5 | 1920×1080 | 25 | 3465 | ~2.3 min |

On-screen timestamp format: `DD/MM/YYYY HH:MM:SS` (e.g. `10/04/2026 20:11:37`).

## Per-camera notes

### CAM 1 — Skincare floor (`CAM_FLOOR_SKIN_01`)

- Wide angle over skincare gondolas: Farmstay, The Face Shop, Good Vibes, The Derma Co, Minimalist, Aqualogica, etc.
- Good for **ZONE_ENTER / ZONE_EXIT / ZONE_DWELL** on skincare sub-zones.
- Customers and staff both visible; staff often in dark uniform.

### CAM 2 — Makeup floor (`CAM_FLOOR_MAKEUP_01`)

- Makeup brand wall: L'Oréal, Alps, Mars, Swiss Beauty, Lakmé, Faces Canada, Maybelline.
- Overlaps conceptually with CAM 1 (same floor, different aisle) — use **visitor_id** tracking, not double-count entries.
- Vanity mirror station visible (left).

### CAM 3 — Entry (`CAM_ENTRY_01`)

- Overhead view of **glass entrance**, promotional sunscreen stand, yellow gondola near door.
- **Critical camera** for entry/exit line-crossing and footfall.
- Define an **entry threshold line** in `store_layout.json` (inbound = ENTRY, outbound = EXIT).

### CAM 4 — Back office (`CAM_BACKOFFICE_01`)

- Storage room: Purplle boxes, purple chair, shelves, water cans — **not customer-facing**.
- Use to train/heuristic **staff presence** (`is_staff=true`) or ignore for visitor analytics.
- Do **not** count people here as store visitors.

### CAM 5 — Billing (`CAM_BILLING_01`)

- Checkout counter with laptops, barcode scanners, POS hardware.
- Staff crouching / stocking near counter — mark as staff when uniform/position heuristics match.
- **Queue depth** and **BILLING_QUEUE_JOIN / ABANDON** events emitted here.
- Correlate with POS: visitor in billing zone within **5 minutes before** transaction timestamp.

## Cross-camera deduplication

- CAM 3 (entry) and CAM 1/2 (floor) may see the same person in one session — one **visitor_id** per visit session, not per camera.
- CAM 4 should never increment visitor counts.

## Sample frames

Reference images: `data/camera_samples/cam{1-5}_{early,mid,late}.jpg`
