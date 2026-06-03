"""Process one CCTV clip: detect, track, emit structured events."""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO

from pipeline.geometry import denorm_bbox, foot_point, line_side, point_in_polygon
from pipeline.schema import StoreEvent, new_event
from pipeline.time_utils import frame_to_utc
from pipeline.track_state import TrackState

ROOT = Path(__file__).resolve().parents[1]
PERSON_CLASS = 0
DWELL_INTERVAL_FRAMES = 30  # ~1s at stride 3 on 30fps ≈ use wall-clock in processor


class VideoProcessor:
    def __init__(
        self,
        layout: dict[str, Any],
        alignment: dict[str, Any],
        *,
        model_name: str = "yolov8n.pt",
        frame_stride: int = 3,
        conf_threshold: float = 0.35,
        device: str = "cpu",
    ) -> None:
        self.layout = layout
        self.alignment = alignment
        self.store_id = layout["store_id"]
        self.frame_stride = frame_stride
        self.conf_threshold = conf_threshold
        self.model = YOLO(model_name)
        self.device = device

        self._visitor_counter = 0
        self._recent_exits: list[tuple[str, int, float]] = []  # visitor_id, frame, x
        self._tracks: dict[int, TrackState] = {}

    def _new_visitor_id(self) -> str:
        self._visitor_counter += 1
        return f"VIS_{secrets.token_hex(3)}"

    def _zones_for_camera(self, camera_id: str) -> list[dict]:
        return [z for z in self.layout["zones"] if z["camera_id"] == camera_id]

    def _is_staff_camera(self, camera_id: str) -> bool:
        cam = next(c for c in self.layout["cameras"] if c["camera_id"] == camera_id)
        return bool(cam.get("staff_only"))

    def _staff_heuristic(
        self, frame: np.ndarray, bbox_norm: tuple[float, float, float, float]
    ) -> bool:
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = bbox_norm
        px1, py1, px2, py2 = (
            int(x1 * w),
            int(y1 * h),
            int(x2 * w),
            int(y2 * h),
        )
        crop = frame[py1:py2, px1:px2]
        if crop.size == 0:
            return False
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        # Dark uniform / black shirt heuristic
        return float(np.mean(gray)) < 75.0

    def process_video(
        self,
        video_path: Path,
        camera_id: str,
    ) -> list[StoreEvent]:
        clip = next(c for c in self.alignment["clips"] if c["camera_id"] == camera_id)
        fps = clip["fps"]
        zones = self._zones_for_camera(camera_id)
        staff_cam = self._is_staff_camera(camera_id)
        entry_cfg = self.layout.get("entry_threshold")
        entry_line = (
            entry_cfg["line"] if entry_cfg and entry_cfg["camera_id"] == camera_id else None
        )
        inbound_below = entry_cfg and entry_cfg.get("inbound_side") == "below"

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video_path}")

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        events: list[StoreEvent] = []
        frame_idx = 0
        processed = 0

        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if frame_idx % self.frame_stride != 0:
                frame_idx += 1
                continue

            results = self.model.track(
                frame,
                persist=True,
                classes=[PERSON_CLASS],
                conf=self.conf_threshold,
                device=self.device,
                verbose=False,
                tracker="bytetrack.yaml",
            )[0]

            queue_depth = self._count_in_queue_zones(results, zones, width, height)

            if results.boxes is not None and results.boxes.id is not None:
                ids = results.boxes.id.int().cpu().tolist()
                boxes = results.boxes.xyxy.cpu().tolist()
                confs = results.boxes.conf.cpu().tolist()

                for tid, box, conf in zip(ids, boxes, confs):
                    bbox_n = denorm_bbox(box, width, height)
                    fx, fy = foot_point(bbox_n)
                    # Staff: back-office camera only (uniform heuristic caused false positives on floor)
                    is_staff = staff_cam

                    state = self._tracks.get(tid)
                    if state is None:
                        visitor_id = self._new_visitor_id()
                        state = TrackState(
                            track_id=tid,
                            visitor_id=visitor_id,
                            is_staff=is_staff,
                        )
                        self._tracks[tid] = state
                    else:
                        state.is_staff = state.is_staff or is_staff

                    ts = frame_to_utc(camera_id, frame_idx, self.alignment)

                    if entry_line and not state.is_staff:
                        events.extend(
                            self._handle_entry_line(
                                state,
                                camera_id,
                                ts,
                                fx,
                                fy,
                                entry_line,
                                inbound_below,
                                frame_idx,
                                conf,
                            )
                        )

                    for zone in zones:
                        if zone.get("staff_only"):
                            continue
                        zid = zone["zone_id"]
                        inside = point_in_polygon(fx, fy, zone["polygon"])
                        events.extend(
                            self._handle_zone(
                                state,
                                camera_id,
                                ts,
                                zid,
                                inside,
                                zone.get("sku_zone"),
                                frame_idx,
                                fps,
                                conf,
                                queue_depth,
                                zone.get("tracks_queue", False),
                                fx,
                            )
                        )

            frame_idx += 1
            processed += 1

        cap.release()
        return events

    def _count_in_queue_zones(
        self, results, zones: list[dict], width: int, height: int
    ) -> int:
        queue_zones = [
            z for z in zones if z.get("tracks_queue") and "QUEUE" in z["zone_id"]
        ]
        if not queue_zones or results.boxes is None:
            return 0
        count = 0
        for box in results.boxes.xyxy.cpu().tolist():
            fx, fy = foot_point(denorm_bbox(box, width, height))
            for z in queue_zones:
                if point_in_polygon(fx, fy, z["polygon"]):
                    count += 1
                    break
        return count

    def _handle_entry_line(
        self,
        state: TrackState,
        camera_id: str,
        ts: str,
        fx: float,
        fy: float,
        line: list[list[float]],
        inbound_below: bool,
        frame_idx: int,
        conf: float,
    ) -> list[StoreEvent]:
        out: list[StoreEvent] = []
        side = line_side(fx, fy, line)
        if state.last_side is None:
            state.last_side = side
            return out

        if state.last_side * side >= 0:
            state.last_side = side
            return out

        # Sign change = line crossing
        entering = side < 0 if inbound_below else side > 0
        state.last_side = side

        if entering and not state.has_entered_store:
            reentry = self._match_reentry(frame_idx, fx)
            if reentry:
                vid = reentry
                ev_type = "REENTRY"
            else:
                vid = state.visitor_id
                ev_type = "ENTRY"
            state.has_entered_store = True
            state.exited = False
            seq = state.next_seq()
            out.append(
                new_event(
                    store_id=self.store_id,
                    camera_id=camera_id,
                    visitor_id=vid,
                    event_type=ev_type,
                    timestamp=ts,
                    is_staff=state.is_staff,
                    confidence=float(conf),
                    session_seq=seq,
                )
            )
            state.visitor_id = vid

        elif not entering and state.has_entered_store and not state.exited:
            state.exited = True
            seq = state.next_seq()
            out.append(
                new_event(
                    store_id=self.store_id,
                    camera_id=camera_id,
                    visitor_id=state.visitor_id,
                    event_type="EXIT",
                    timestamp=ts,
                    is_staff=state.is_staff,
                    confidence=float(conf),
                    session_seq=seq,
                )
            )
            self._recent_exits.append((state.visitor_id, frame_idx, fx))

        return out

    def _entry_zone_transition(
        self,
        state: TrackState,
        camera_id: str,
        ts: str,
        zone_id: str,
        frame_idx: int,
        fx: float,
        *,
        entering: bool,
        conf: float,
    ) -> list[StoreEvent]:
        """ENTRY when moving into ENTRY_INSIDE; EXIT when leaving inside lobby."""
        out: list[StoreEvent] = []
        if zone_id == "ENTRY_INSIDE" and entering and not state.has_entered_store:
            reentry = self._match_reentry(frame_idx, fx)
            ev_type = "REENTRY" if reentry else "ENTRY"
            vid = reentry or state.visitor_id
            state.has_entered_store = True
            state.exited = False
            state.visitor_id = vid
            seq = state.next_seq()
            out.append(
                new_event(
                    store_id=self.store_id,
                    camera_id=camera_id,
                    visitor_id=vid,
                    event_type=ev_type,
                    timestamp=ts,
                    is_staff=state.is_staff,
                    confidence=float(conf),
                    session_seq=seq,
                )
            )
        elif zone_id == "ENTRY_INSIDE" and not entering and state.has_entered_store:
            state.exited = True
            state.has_entered_store = False
            seq = state.next_seq()
            out.append(
                new_event(
                    store_id=self.store_id,
                    camera_id=camera_id,
                    visitor_id=state.visitor_id,
                    event_type="EXIT",
                    timestamp=ts,
                    is_staff=state.is_staff,
                    confidence=float(conf),
                    session_seq=seq,
                )
            )
            self._recent_exits.append((state.visitor_id, frame_idx, fx))
        return out

    def _match_reentry(self, frame_idx: int, fx: float, window: int = 900):
        """~30s at 30fps for re-entry match after EXIT."""
        for vid, exit_frame, x in reversed(self._recent_exits):
            if frame_idx - exit_frame > window:
                continue
            if abs(fx - x) < 0.2:
                return vid
        return None

    def _handle_zone(
        self,
        state: TrackState,
        camera_id: str,
        ts: str,
        zone_id: str,
        inside: bool,
        sku_zone: str | None,
        frame_idx: int,
        fps: float,
        conf: float,
        queue_depth: int,
        tracks_queue: bool,
        fx: float = 0.5,
    ) -> list[StoreEvent]:
        out: list[StoreEvent] = []
        was_inside = zone_id in state.zones_inside

        if inside and not was_inside:
            state.zones_inside.add(zone_id)
            state.zone_enter_frame[zone_id] = frame_idx
            state.last_dwell_emit_frame[zone_id] = frame_idx
            seq = state.next_seq()
            ev_type = "ZONE_ENTER"
            qd = None
            if tracks_queue and queue_depth > 0:
                ev_type = "BILLING_QUEUE_JOIN"
                state.billing_joined = True
                qd = queue_depth
            out.append(
                new_event(
                    store_id=self.store_id,
                    camera_id=camera_id,
                    visitor_id=state.visitor_id,
                    event_type=ev_type,
                    timestamp=ts,
                    zone_id=zone_id,
                    is_staff=state.is_staff,
                    confidence=float(conf),
                    sku_zone=sku_zone,
                    queue_depth=qd,
                    session_seq=seq,
                )
            )
            if not state.is_staff:
                out.extend(
                    self._entry_zone_transition(
                        state,
                        camera_id,
                        ts,
                        zone_id,
                        frame_idx,
                        fx,
                        entering=True,
                        conf=conf,
                    )
                )

        elif not inside and was_inside:
            state.zones_inside.discard(zone_id)
            seq = state.next_seq()
            out.append(
                new_event(
                    store_id=self.store_id,
                    camera_id=camera_id,
                    visitor_id=state.visitor_id,
                    event_type="ZONE_EXIT",
                    timestamp=ts,
                    zone_id=zone_id,
                    is_staff=state.is_staff,
                    confidence=float(conf),
                    sku_zone=sku_zone,
                    session_seq=seq,
                )
            )
            if not state.is_staff:
                out.extend(
                    self._entry_zone_transition(
                        state,
                        camera_id,
                        ts,
                        zone_id,
                        frame_idx,
                        fx,
                        entering=False,
                        conf=conf,
                    )
                )

        elif inside and was_inside:
            enter_f = state.zone_enter_frame.get(zone_id, frame_idx)
            dwell_frames = frame_idx - enter_f
            dwell_ms = int(dwell_frames / fps * 1000)
            last_emit = state.last_dwell_emit_frame.get(zone_id, enter_f)
            # Emit dwell every ~30s wall time
            if dwell_ms >= 30000 and (frame_idx - last_emit) >= int(fps * 30):
                state.last_dwell_emit_frame[zone_id] = frame_idx
                seq = state.next_seq()
                out.append(
                    new_event(
                        store_id=self.store_id,
                        camera_id=camera_id,
                        visitor_id=state.visitor_id,
                        event_type="ZONE_DWELL",
                        timestamp=ts,
                        zone_id=zone_id,
                        dwell_ms=30000,
                        is_staff=state.is_staff,
                        confidence=float(conf),
                        sku_zone=sku_zone,
                        session_seq=seq,
                    )
                )

        return out


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())
