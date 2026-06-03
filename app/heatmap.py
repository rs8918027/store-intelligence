"""Zone heatmap metrics."""

from __future__ import annotations

from collections import defaultdict

from app.metrics import fetch_customer_events
from app.models import HeatmapZone, StoreHeatmap
from app.sessions import build_sessions, unique_visitors


def compute_heatmap(conn, store_id: str) -> StoreHeatmap:
    events = fetch_customer_events(conn, store_id)
    sessions = build_sessions(events)
    session_count = unique_visitors(sessions)

    visit_freq: dict[str, int] = defaultdict(int)
    dwell_sum: dict[str, int] = defaultdict(int)
    dwell_n: dict[str, int] = defaultdict(int)

    retail_zones = set()
    for ev in events:
        zid = ev.get("zone_id")
        if not zid or zid.startswith("ENTRY"):
            continue
        retail_zones.add(zid)
        if ev["event_type"] == "ZONE_ENTER":
            visit_freq[zid] += 1
        if ev["event_type"] == "ZONE_DWELL":
            dwell_sum[zid] += ev.get("dwell_ms") or 0
            dwell_n[zid] += 1

    if not retail_zones:
        return StoreHeatmap(store_id=store_id, zones=[], data_confidence="LOW")

    max_freq = max(visit_freq.values()) or 1
    zones = []
    for zid in sorted(retail_zones):
        freq = visit_freq[zid]
        avg = dwell_sum[zid] / dwell_n[zid] if dwell_n[zid] else 0.0
        intensity = int(round(100 * freq / max_freq))
        zones.append(
            HeatmapZone(
                zone_id=zid,
                visit_frequency=freq,
                avg_dwell_ms=avg,
                intensity=intensity,
            )
        )

    confidence = "HIGH" if session_count >= 20 else "LOW"
    return StoreHeatmap(store_id=store_id, zones=zones, data_confidence=confidence)
