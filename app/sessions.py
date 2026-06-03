"""Build visitor sessions from events (no double-count on REENTRY)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, List, Optional


def parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


@dataclass
class Session:
    visitor_id: str
    store_id: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    reached_zones: set[str] = field(default_factory=set)
    reached_billing: bool = False
    reached_queue: bool = False
    abandoned_queue: bool = False
    is_staff: bool = False

    @property
    def is_open(self) -> bool:
        return self.ended_at is None


def build_sessions(events: List[dict[str, Any]]) -> List[Session]:
    """One session per ENTRY; REENTRY reopens same visitor without new unique visitor."""
    by_visitor: dict[str, List[Session]] = {}
    active: dict[str, Session] = {}

    sorted_events = sorted(events, key=lambda e: e["timestamp"])

    for ev in sorted_events:
        if ev.get("is_staff"):
            continue
        vid = ev["visitor_id"]
        et = ev["event_type"]
        ts = parse_ts(ev["timestamp"])
        zid = ev.get("zone_id")

        if et in ("ENTRY", "REENTRY"):
            if vid in active and active[vid].is_open:
                continue
            sess = Session(
                visitor_id=vid,
                store_id=ev["store_id"],
                started_at=ts,
            )
            active[vid] = sess
            by_visitor.setdefault(vid, []).append(sess)

        elif et == "EXIT":
            if vid in active and active[vid].is_open:
                active[vid].ended_at = ts

        if vid not in active:
            continue
        sess = active[vid]
        if zid:
            sess.reached_zones.add(zid)
        if zid in ("BILLING", "BILLING_QUEUE") or et == "BILLING_QUEUE_JOIN":
            sess.reached_billing = True
        if et == "BILLING_QUEUE_JOIN":
            sess.reached_queue = True
        if et == "BILLING_QUEUE_ABANDON":
            sess.abandoned_queue = True

    sessions: List[Session] = []
    for vid, sess_list in by_visitor.items():
        for s in sess_list:
            if s.ended_at is None:
                s.ended_at = s.started_at
            sessions.append(s)
    return sessions


def unique_visitors(sessions: List[Session]) -> int:
    return len({s.visitor_id for s in sessions})
