"""Operational anomaly detection."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from app.metrics import compute_metrics, fetch_customer_events
from app.models import Anomaly, StoreAnomalies
from app.sessions import parse_ts


def compute_anomalies(conn, store_id: str) -> StoreAnomalies:
    events = fetch_customer_events(conn, store_id)
    anomalies: list[Anomaly] = []
    now = datetime.now(timezone.utc)

    if not events:
        return StoreAnomalies(store_id=store_id, anomalies=[])

    last_ts = parse_ts(events[-1]["timestamp"])
    if (now - last_ts).total_seconds() > 600:
        anomalies.append(
            Anomaly(
                type="STALE_FEED",
                severity="WARN",
                message=f"No events for {int((now - last_ts).total_seconds() // 60)} minutes",
                suggested_action="Check CCTV ingest pipeline and camera connectivity",
            )
        )

    # Queue spike: recent queue_depth >= 3
    for ev in reversed(events[-50:]):
        if ev["event_type"] == "BILLING_QUEUE_JOIN":
            qd = (ev.get("metadata") or {}).get("queue_depth") or 0
            if qd >= 3:
                anomalies.append(
                    Anomaly(
                        type="BILLING_QUEUE_SPIKE",
                        severity="CRITICAL" if qd >= 5 else "WARN",
                        message=f"Billing queue depth at {qd}",
                        suggested_action="Open additional billing counter or redirect staff to checkout",
                        zone_id="BILLING_QUEUE",
                    )
                )
                break

    # Dead zone: no ZONE_ENTER in 30 min (scaled for short clips: use 2 min if data span < 30m)
    span = parse_ts(events[-1]["timestamp"]) - parse_ts(events[0]["timestamp"])
    dead_window = min(30, max(2, span.total_seconds() / 60 / 2))  # minutes
    cutoff = now - timedelta(minutes=dead_window)
    last_zone_enter: dict[str, datetime] = {}
    for ev in events:
        if ev["event_type"] == "ZONE_ENTER" and ev.get("zone_id"):
            last_zone_enter[ev["zone_id"]] = parse_ts(ev["timestamp"])

    for zid, ts in last_zone_enter.items():
        if zid.startswith("ENTRY") or zid == "STAFF_BACKOFFICE":
            continue
        if ts < cutoff:
            anomalies.append(
                Anomaly(
                    type="DEAD_ZONE",
                    severity="INFO",
                    message=f"No visits to {zid} in {int(dead_window)}+ minutes",
                    suggested_action="Review merchandising or staffing for this zone",
                    zone_id=zid,
                )
            )

    # Conversion drop vs baseline from full ingested history
    metrics = compute_metrics(conn, store_id)
    baseline_rate = 0.15
    if metrics.unique_visitors >= 3 and metrics.conversion_rate < baseline_rate * 0.5:
        anomalies.append(
            Anomaly(
                type="CONVERSION_DROP",
                severity="WARN",
                message=(
                    f"Conversion rate {metrics.conversion_rate:.1%} "
                    f"below baseline ~{baseline_rate:.0%}"
                ),
                suggested_action="Inspect billing wait times and in-store promotions",
            )
        )

    return StoreAnomalies(store_id=store_id, anomalies=anomalies)
