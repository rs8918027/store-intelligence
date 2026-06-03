#!/usr/bin/env python3
"""Live dashboard for Store Intelligence API.

Streams events from events.jsonl into the API and displays real-time metrics
in a terminal dashboard using rich. Demonstrates that pipeline and API are
genuinely connected in real-time.

Usage:
    python app/dashboard.py --events-file data/events.jsonl --api-url http://localhost:8000
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import requests
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


class StoreIntelligenceDashboard:
    def __init__(self, api_url: str = "http://localhost:8000", store_id: str = "ST1008"):
        self.api_url = api_url
        self.store_id = store_id
        self.console = Console()
        self.events_ingested = 0
        self.batches_sent = 0
        self.api_errors = 0

    def load_events(self, events_file: Path) -> list[dict[str, Any]]:
        """Load events from JSONL file."""
        events = []
        if not events_file.exists():
            self.console.print(f"[red]Error: {events_file} not found[/red]")
            return events

        with events_file.open() as f:
            for line in f:
                if line.strip():
                    try:
                        events.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return events

    def ingest_batch(self, events: list[dict]) -> dict[str, Any]:
        """Send a batch of events to the API."""
        try:
            response = requests.post(
                f"{self.api_url}/events/ingest",
                json={"events": events},
                timeout=5,
            )
            if response.status_code == 200:
                return response.json()
            else:
                self.api_errors += 1
                return {"accepted": 0, "duplicates": 0, "rejected": 0, "errors": []}
        except Exception as e:
            self.console.print(f"[red]Ingest error: {e}[/red]")
            self.api_errors += 1
            return {"accepted": 0, "duplicates": 0, "rejected": 0, "errors": []}

    def fetch_metrics(self) -> dict[str, Any]:
        """Fetch current store metrics from API."""
        try:
            response = requests.get(
                f"{self.api_url}/stores/{self.store_id}/metrics",
                timeout=5,
            )
            if response.status_code == 200:
                return response.json()
            else:
                return {}
        except Exception:
            return {}

    def fetch_funnel(self) -> dict[str, Any]:
        """Fetch conversion funnel from API."""
        try:
            response = requests.get(
                f"{self.api_url}/stores/{self.store_id}/funnel",
                timeout=5,
            )
            if response.status_code == 200:
                return response.json()
            else:
                return {}
        except Exception:
            return {}

    def fetch_anomalies(self) -> dict[str, Any]:
        """Fetch active anomalies from API."""
        try:
            response = requests.get(
                f"{self.api_url}/stores/{self.store_id}/anomalies",
                timeout=5,
            )
            if response.status_code == 200:
                return response.json()
            else:
                return {}
        except Exception:
            return {}

    def build_dashboard(self) -> Panel:
        """Build the live dashboard display."""
        metrics = self.fetch_metrics()
        funnel = self.fetch_funnel()
        anomalies = self.fetch_anomalies()

        # Metrics table
        metrics_table = Table(title="📊 Store Metrics", show_header=True)
        metrics_table.add_column("Metric", style="cyan")
        metrics_table.add_column("Value", style="magenta")

        metrics_table.add_row(
            "Unique Visitors",
            str(metrics.get("unique_visitors", 0)),
        )
        metrics_table.add_row(
            "Conversion Rate",
            f"{metrics.get('conversion_rate', 0):.1%}",
        )
        metrics_table.add_row(
            "Purchases",
            str(metrics.get("purchases", 0)),
        )
        metrics_table.add_row(
            "Queue Depth",
            str(metrics.get("queue_depth", 0)),
        )
        metrics_table.add_row(
            "Abandonment Rate",
            f"{metrics.get('abandonment_rate', 0):.1%}",
        )

        # Dwell by zone
        dwell_table = Table(title="⏱️ Avg Dwell by Zone", show_header=True)
        dwell_table.add_column("Zone", style="cyan")
        dwell_table.add_column("Dwell (s)", style="green")
        dwell_table.add_column("Visits", style="yellow")

        for zone_dwell in metrics.get("avg_dwell_by_zone", [])[:5]:
            dwell_table.add_row(
                zone_dwell.get("zone_id", "?"),
                f"{zone_dwell.get('avg_dwell_ms', 0) / 1000:.1f}",
                str(zone_dwell.get("visit_count", 0)),
            )

        # Funnel table
        funnel_table = Table(title="🔗 Conversion Funnel", show_header=True)
        funnel_table.add_column("Stage", style="cyan")
        funnel_table.add_column("Count", style="green")
        funnel_table.add_column("Drop-off %", style="red")

        for stage in funnel.get("stages", []):
            funnel_table.add_row(
                stage.get("stage", "?"),
                str(stage.get("count", 0)),
                f"{stage.get('drop_off_pct', 0):.1f}%",
            )

        # Anomalies
        anomalies_text = Text()
        if anomalies.get("anomalies"):
            for anom in anomalies["anomalies"][:3]:
                severity_color = {
                    "INFO": "blue",
                    "WARN": "yellow",
                    "CRITICAL": "red",
                }.get(anom.get("severity", "INFO"), "white")
                anomalies_text.append(
                    f"[{severity_color}]●[/{severity_color}] {anom.get('type', '?')}: "
                    f"{anom.get('message', '')}\n"
                )
        else:
            anomalies_text.append("[green]✓ No active anomalies[/green]")

        anomalies_panel = Panel(anomalies_text, title="⚠️ Anomalies")

        # Ingestion stats
        stats_table = Table(show_header=False)
        stats_table.add_row("Events Ingested", str(self.events_ingested))
        stats_table.add_row("Batches Sent", str(self.batches_sent))
        stats_table.add_row("API Errors", str(self.api_errors))

        stats_panel = Panel(stats_table, title="📈 Ingestion Stats")

        # Combine all into one display
        combined = Table.grid(padding=1)
        combined.add_row(metrics_table, dwell_table)
        combined.add_row(funnel_table)
        combined.add_row(anomalies_panel)
        combined.add_row(stats_panel)

        return Panel(
            combined,
            title="[bold cyan]Store Intelligence Live Dashboard[/bold cyan]",
            border_style="cyan",
        )

    def run(self, events_file: Path, batch_size: int = 10, delay_per_batch: float = 2.0):
        """Run the live dashboard with streaming events."""
        self.console.print(
            "[bold cyan]🎬 Store Intelligence Dashboard[/bold cyan]\n"
            f"API: {self.api_url}\n"
            f"Store: {self.store_id}\n"
        )

        events = self.load_events(events_file)
        if not events:
            self.console.print("[red]No events to stream[/red]")
            return

        self.console.print(f"[green]Loaded {len(events)} events from {events_file}[/green]")
        self.console.print(f"[yellow]Streaming at batch size {batch_size}, {delay_per_batch}s delay[/yellow]\n")

        # Start live display
        with Live(self.build_dashboard(), refresh_per_second=1, console=self.console) as live:
            for i in range(0, len(events), batch_size):
                batch = events[i : i + batch_size]
                result = self.ingest_batch(batch)

                self.events_ingested += result.get("accepted", 0)
                self.batches_sent += 1

                # Update display
                live.update(self.build_dashboard())

                # Small delay between batches
                time.sleep(delay_per_batch)

        self.console.print("\n[green]✓ Dashboard complete[/green]")
        self.console.print(f"[cyan]Total events ingested: {self.events_ingested}[/cyan]")


def main():
    parser = argparse.ArgumentParser(description="Live Store Intelligence Dashboard")
    parser.add_argument(
        "--events-file",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "events.jsonl",
        help="Path to events JSONL file",
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="http://localhost:8000",
        help="API base URL",
    )
    parser.add_argument(
        "--store-id",
        type=str,
        default="ST1008",
        help="Store ID to fetch metrics for",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="Number of events per batch",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Delay between batches (seconds)",
    )

    args = parser.parse_args()

    dashboard = StoreIntelligenceDashboard(api_url=args.api_url, store_id=args.store_id)
    dashboard.run(args.events_file, batch_size=args.batch_size, delay_per_batch=args.delay)


if __name__ == "__main__":
    main()
