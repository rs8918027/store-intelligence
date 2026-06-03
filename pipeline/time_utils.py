"""Map video frame index to ISO-8601 UTC event timestamps."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "timestamp_alignment.json"


def load_alignment(path: Path | None = None) -> dict:
    p = path or CONFIG_PATH
    return json.loads(p.read_text())


def frame_to_utc(
    camera_id: str,
    frame_index: int,
    alignment: dict | None = None,
) -> str:
    """Return ISO-8601 UTC timestamp for a frame on the given camera."""
    alignment = alignment or load_alignment()
    clip = next(c for c in alignment["clips"] if c["camera_id"] == camera_id)
    start = datetime.strptime(clip["clip_start_local"], "%Y-%m-%dT%H:%M:%S").replace(
        tzinfo=IST
    )
    offset = timedelta(seconds=frame_index / clip["fps"])
    utc = (start + offset).astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def frame_to_local_iso(
    camera_id: str,
    frame_index: int,
    alignment: dict | None = None,
) -> str:
    alignment = alignment or load_alignment()
    clip = next(c for c in alignment["clips"] if c["camera_id"] == camera_id)
    start = datetime.strptime(clip["clip_start_local"], "%Y-%m-%dT%H:%M:%S").replace(
        tzinfo=IST
    )
    offset = timedelta(seconds=frame_index / clip["fps"])
    local = start + offset
    return local.isoformat()
