#!/usr/bin/env python3
"""Convert Brigade POS CSV to challenge pos_transactions.csv format."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT.parent / "Brigade_Bangalore_10_April_26 (1)bc6219c.csv"
DEFAULT_OUTPUT = ROOT / "data" / "pos_transactions.csv"


def parse_order_time(date_str: str, time_str: str) -> datetime:
    local = datetime.strptime(f"{date_str} {time_str}", "%d-%m-%Y %H:%M:%S")
    return local.replace(tzinfo=IST)


def aggregate_orders(rows: list[dict]) -> dict[str, dict]:
    orders: dict[str, dict] = defaultdict(lambda: {"basket": 0.0, "lines": 0})
    for r in rows:
        oid = r["order_id"]
        orders[oid]["store_id"] = r["store_id"]
        orders[oid]["date"] = r["order_date"]
        orders[oid]["time"] = r["order_time"]
        orders[oid]["lines"] += 1
        try:
            orders[oid]["basket"] += float(r["total_amount"] or 0)
        except ValueError:
            orders[oid]["basket"] += float(r.get("NMV") or 0)
    return orders


def write_pos_csv(orders: dict[str, dict], output: Path) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    for oid, o in sorted(
        orders.items(),
        key=lambda x: parse_order_time(x[1]["date"], x[1]["time"]),
    ):
        ts = parse_order_time(o["date"], o["time"]).astimezone(timezone.utc)
        records.append(
            {
                "store_id": o["store_id"],
                "transaction_id": f"TXN_{oid}",
                "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "basket_value_inr": f"{o['basket']:.2f}",
            }
        )

    with output.open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["store_id", "transaction_id", "timestamp", "basket_value_inr"],
        )
        w.writeheader()
        w.writerows(records)
    return len(records)


def main() -> None:
    p = argparse.ArgumentParser(description="Normalize Brigade POS CSV")
    p.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    p.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    p.add_argument(
        "--video-window",
        action="store_true",
        help="Also write pos_transactions_video_window.csv for CCTV overlap",
    )
    args = p.parse_args()

    with args.input.open() as f:
        rows = list(csv.DictReader(f))

    orders = aggregate_orders(rows)
    n = write_pos_csv(orders, args.output)
    print(f"Wrote {n} transactions to {args.output}")

    if args.video_window:
        align_path = ROOT / "config" / "timestamp_alignment.json"
        if align_path.exists():
            import json

            align = json.loads(align_path.read_text())
            start = datetime.fromisoformat(align["analysis_window_start_local"])
            end = datetime.fromisoformat(align["analysis_window_end_local"])
            if start.tzinfo is None:
                start = start.replace(tzinfo=IST)
                end = end.replace(tzinfo=IST)
        else:
            start = datetime(2026, 4, 10, 20, 8, 6, tzinfo=IST)
            end = datetime(2026, 4, 10, 20, 12, 47, tzinfo=IST)

        filtered = {
            oid: o
            for oid, o in orders.items()
            if start <= parse_order_time(o["date"], o["time"]) <= end
        }
        out2 = args.output.parent / "pos_transactions_video_window.csv"
        n2 = write_pos_csv(filtered, out2)
        print(f"Wrote {n2} transactions in video window to {out2}")


if __name__ == "__main__":
    main()
