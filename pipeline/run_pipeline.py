#!/usr/bin/env python3
"""Run detection on all CCTV clips and write events.jsonl."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.postprocess import add_abandon_events
from pipeline.schema import StoreEvent
from pipeline.video_processor import VideoProcessor, load_json

DEFAULT_FOOTAGE = ROOT.parent / "CCTV Footage"
DEFAULT_OUTPUT = ROOT / "data" / "events.jsonl"


def camera_to_file(layout: dict, camera_id: str) -> str:
    cam = next(c for c in layout["cameras"] if c["camera_id"] == camera_id)
    return cam["source_file"]


def main() -> None:
    p = argparse.ArgumentParser(description="Purplle store detection pipeline")
    p.add_argument("--footage-dir", type=Path, default=DEFAULT_FOOTAGE)
    p.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    p.add_argument("--camera", type=str, default=None, help="Process single camera_id")
    p.add_argument("--frame-stride", type=int, default=3)
    p.add_argument("--conf", type=float, default=0.35)
    p.add_argument("--device", type=str, default="cpu")
    p.add_argument("--skip-abandon", action="store_true")
    p.add_argument("--model", type=str, default="yolov8n.pt")
    args = p.parse_args()

    layout = load_json(ROOT / "config" / "store_layout.json")
    alignment = load_json(ROOT / "config" / "timestamp_alignment.json")

    processor = VideoProcessor(
        layout,
        alignment,
        model_name=args.model,
        frame_stride=args.frame_stride,
        conf_threshold=args.conf,
        device=args.device,
    )

    cameras = layout["cameras"]
    if args.camera:
        cameras = [c for c in cameras if c["camera_id"] == args.camera]

    all_events: list[StoreEvent] = []
    for cam in cameras:
        cid = cam["camera_id"]
        fname = cam["source_file"]
        path = args.footage_dir / fname
        if not path.exists():
            print(f"SKIP {cid}: missing {path}", file=sys.stderr)
            continue
        print(f"Processing {cid} ({fname})...")
        events = processor.process_video(path, cid)
        print(f"  -> {len(events)} events")
        all_events.extend(events)

    if not args.skip_abandon:
        pos_path = ROOT / "data" / "pos_transactions.csv"
        if pos_path.exists():
            before = len(all_events)
            all_events = add_abandon_events(all_events, pos_path)
            print(f"Added {len(all_events) - before} BILLING_QUEUE_ABANDON events")

    all_events.sort(key=lambda e: e.timestamp)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w") as f:
        for ev in all_events:
            f.write(ev.to_jsonl() + "\n")

    types: dict[str, int] = {}
    for ev in all_events:
        types[ev.event_type] = types.get(ev.event_type, 0) + 1
    print(f"\nWrote {len(all_events)} events to {args.output}")
    print("By type:", json.dumps(types, indent=2))


if __name__ == "__main__":
    main()
