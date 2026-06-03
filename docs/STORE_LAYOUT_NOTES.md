# Store layout notes

The file `Brigade Road - Store layoutc5f5d56.xlsx` contains **two embedded layout images** (“Revised” / “Current”) and no machine-readable zone coordinates.

`config/store_layout.json` was built from:

1. **Camera mapping** ([CAMERA_MAP.md](./CAMERA_MAP.md))
2. **Visible departments** on each camera (skincare vs makeup vs billing)
3. **POS CSV** `dep_name` → zone mapping (`department_to_zone`)
4. **Approximate polygons** (normalized 0–1) — refine with `pipeline/calibrate_zones.py` (to be added) or a simple UI overlay

## Calibrating zones

Polygons are initial guesses. Before final scoring:

1. Overlay `config/store_layout.json` zones on `data/camera_samples/*.jpg`
2. Adjust polygon vertices per camera
3. Tune `entry_threshold.line` on CAM 3 so inbound/outbound matches the glass door

## POS vs video timing

| Window | Local time (IST) |
|--------|------------------|
| CCTV clips (all cams) | ~20:08:06 – 20:12:47 |
| POS during that window | **0 transactions** |
| Nearest POS after clips | 20:25:04 (`TXN_104383803`) |

For **conversion rate** during video replay, either:

- Use full-day `data/pos_transactions.csv` when testing the API, or
- Accept that this short evening clip may show **visitors without matched purchases** in-window (valid edge case: “zero purchases in window”).
