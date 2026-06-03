"""Per-track state for zone dwell and session sequencing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TrackState:
    track_id: int
    visitor_id: str
    is_staff: bool = False
    session_seq: int = 0
    zones_inside: set[str] = field(default_factory=set)
    zone_enter_frame: dict[str, int] = field(default_factory=dict)
    last_dwell_emit_frame: dict[str, int] = field(default_factory=dict)
    last_side: Optional[float] = None
    has_entered_store: bool = False
    exited: bool = False
    billing_joined: bool = False

    def next_seq(self) -> int:
        self.session_seq += 1
        return self.session_seq
