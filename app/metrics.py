"""Store metrics computation."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, List

from app.config import POS_WINDOW_SECONDS
from app.db import row_to_event
from app.models import StoreMetrics, ZoneDwellMetric
from app.sessions import build_sessions, parse_ts, unique_visitors


def fetch_customer_events(conn, store_id: str) -> List[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM events
        WHERE store_id = ? AND is_staff = 0
        ORDER BY timestamp
        """,
        (store_id,),
    ).fetchall()
    return [row_to_event(r) for r in rows]


def fetch_pos(conn, store_id: str) -> List[dict]:
    rows = conn.execute(
        "SELECT * FROM pos_transactions WHERE store_id = ? ORDER BY timestamp",
        (store_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def visitor_in_billing_before_txn(
    events: List[dict], visitor_id: str, txn_ts: datetime, window_sec: int
) -> bool:
    billing_zones = {"BILLING", "BILLING_QUEUE"}
    for ev in events:
        if ev["visitor_id"] != visitor_id:
            continue
        at_billing = ev.get("zone_id") in billing_zones or ev["event_type"] == (
            "BILLING_QUEUE_JOIN"
        )
        if not at_billing:
            continue
        delta = (txn_ts - parse_ts(ev["timestamp"])).total_seconds()
        if 0 <= delta <= window_sec:
            return True
    return False


def count_conversions(
    events: List[dict], sessions, pos_rows: List[dict], window_sec: int
) -> int:
    converted_visitors: set[str] = set()
    for pos in pos_rows:
        txn_ts = parse_ts(pos["timestamp"])
        for sess in sessions:
            if visitor_in_billing_before_txn(events, sess.visitor_id, txn_ts, window_sec):
                converted_visitors.add(sess.visitor_id)
                break
    return len(converted_visitors)


def compute_metrics(conn, store_id: str) -> StoreMetrics:
    events = fetch_customer_events(conn, store_id)
    sessions = build_sessions(events)
    pos_rows = fetch_pos(conn, store_id)

    visitors = unique_visitors(sessions)
    purchases = count_conversions(events, sessions, pos_rows, POS_WINDOW_SECONDS)
    conversion_rate = (purchases / visitors) if visitors else 0.0

    dwell_sum: dict[str, int] = defaultdict(int)
    dwell_count: dict[str, int] = defaultdict(int)
    visit_count: dict[str, int] = defaultdict(int)

    for ev in events:
        zid = ev.get("zone_id")
        if not zid:
            continue
        if ev["event_type"] == "ZONE_ENTER":
            visit_count[zid] += 1
        elif ev["event_type"] == "ZONE_DWELL":
            dwell_sum[zid] += ev.get("dwell_ms") or 0
            dwell_count[zid] += 1

    avg_dwell = []
    for zid in sorted(set(list(dwell_sum.keys()) + list(visit_count.keys()))):
        cnt = dwell_count[zid] or 1
        avg_dwell.append(
            ZoneDwellMetric(
                zone_id=zid,
                avg_dwell_ms=dwell_sum[zid] / cnt if dwell_count[zid] else 0.0,
                visit_count=visit_count[zid],
            )
        )

    queue_depth = 0
    for ev in reversed(events):
        if ev["event_type"] == "BILLING_QUEUE_JOIN":
            qd = (ev.get("metadata") or {}).get("queue_depth")
            if qd is not None:
                queue_depth = int(qd)
                break

    abandoned = sum(1 for s in sessions if s.abandoned_queue)
    queue_joins = sum(1 for ev in events if ev["event_type"] == "BILLING_QUEUE_JOIN")
    abandon_rate = (abandoned / queue_joins) if queue_joins else 0.0

    return StoreMetrics(
        store_id=store_id,
        unique_visitors=visitors,
        conversion_rate=round(conversion_rate, 4),
        purchases=purchases,
        avg_dwell_by_zone=avg_dwell,
        queue_depth=queue_depth,
        abandonment_rate=round(abandon_rate, 4),
    )
