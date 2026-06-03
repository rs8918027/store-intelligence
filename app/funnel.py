"""Conversion funnel by session."""

from __future__ import annotations

from app.metrics import fetch_customer_events, fetch_pos, count_conversions
from app.models import FunnelStage, StoreFunnel
from app.sessions import build_sessions, unique_visitors


def compute_funnel(conn, store_id: str) -> StoreFunnel:
    events = fetch_customer_events(conn, store_id)
    sessions = build_sessions(events)
    pos_rows = fetch_pos(conn, store_id)

    total = unique_visitors(sessions)
    if total == 0:
        return StoreFunnel(
            store_id=store_id,
            total_sessions=0,
            stages=[
                FunnelStage(stage="Entry", count=0, drop_off_pct=0.0),
                FunnelStage(stage="Zone Visit", count=0, drop_off_pct=0.0),
                FunnelStage(stage="Billing Queue", count=0, drop_off_pct=0.0),
                FunnelStage(stage="Purchase", count=0, drop_off_pct=0.0),
            ],
        )

    entry_count = total
    skip_zones = {"ENTRY_OUTSIDE", "ENTRY_INSIDE", None}
    zone_visitors = {
        ev["visitor_id"]
        for ev in events
        if ev["event_type"] == "ZONE_ENTER" and ev.get("zone_id") not in skip_zones
    }
    zone_visit = len(zone_visitors)
    billing_visitors = {
        ev["visitor_id"]
        for ev in events
        if ev["event_type"] in ("BILLING_QUEUE_JOIN", "ZONE_ENTER")
        and ev.get("zone_id") in ("BILLING", "BILLING_QUEUE")
    }
    billing = len(billing_visitors)
    purchases = count_conversions(events, sessions, pos_rows, 300)

    counts = [entry_count, zone_visit, billing, purchases]
    names = ["Entry", "Zone Visit", "Billing Queue", "Purchase"]
    stages = []
    for i, (name, count) in enumerate(zip(names, counts)):
        prev = counts[i - 1] if i > 0 else count
        drop = ((prev - count) / prev * 100.0) if prev > 0 and i > 0 else 0.0
        stages.append(FunnelStage(stage=name, count=count, drop_off_pct=round(drop, 2)))

    return StoreFunnel(store_id=store_id, stages=stages, total_sessions=total)
