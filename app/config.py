"""Application configuration."""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("DATA_DIR", str(ROOT / "data")))
CONFIG_DIR = ROOT / "config"
DB_PATH = Path(os.environ.get("DATABASE_URL", str(DATA_DIR / "store.db")).replace("sqlite:///", ""))
POS_PATH = DATA_DIR / "pos_transactions.csv"
LAYOUT_PATH = CONFIG_DIR / "store_layout.json"
STALE_FEED_SECONDS = int(os.environ.get("STALE_FEED_SECONDS", "600"))
POS_WINDOW_SECONDS = int(os.environ.get("POS_WINDOW_SECONDS", "300"))


def load_layout() -> dict:
    return json.loads(LAYOUT_PATH.read_text())


def resolve_store_id(store_id: str, layout: dict) -> str:
    if store_id == layout["store_id"]:
        return store_id
    aliases = layout.get("aliases") or []
    if store_id in aliases:
        return layout["store_id"]
    return store_id
