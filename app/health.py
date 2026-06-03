"""Service health checks."""

from __future__ import annotations

from datetime import datetime, timezone

from app.config import STALE_FEED_SECONDS
from app.models import StoreHealth
from app.sessions import parse_ts


def compute_health(conn) -> StoreHealth:
    rows = conn.execute(
        """
        SELECT store_id, MAX(timestamp) AS last_ts, COUNT(*) AS cnt
        FROM events GROUP BY store_id
        """
    ).fetchall()
    now = datetime.now(timezone.utc)
    stores = []
    degraded = False
    for r in rows:
        last_ts = parse_ts(r["last_ts"]) if r["last_ts"] else None
        lag_sec = (now - last_ts).total_seconds() if last_ts else 99999
        stale = lag_sec > STALE_FEED_SECONDS
        if stale:
            degraded = True
        stores.append(
            {
                "store_id": r["store_id"],
                "last_event_timestamp": r["last_ts"],
                "event_count": r["cnt"],
                "lag_seconds": int(lag_sec),
                "warnings": ["STALE_FEED"] if stale else [],
            }
        )
    status = "degraded" if degraded else "ok"
    if not stores:
        status = "ok"
    return StoreHealth(status=status, stores=stores)
