"""
signals/sources.py — Feed definitions for joe-intel.

Reads from config/brand_config.json. Do not hardcode URLs here.
All sources are RSS only — no Reddit. No Kalshi.
"""
from __future__ import annotations

import json
from pathlib import Path

_CONFIG_PATH = Path(__file__).parent.parent / "config" / "brand_config.json"


def _load_config() -> dict:
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_primary_feeds() -> list[tuple[str, str]]:
    cfg = _load_config()
    sources = cfg.get("signal_sources", {}).get("primary", [])
    return [(s["name"], s["url"]) for s in sources if s.get("type") == "rss"]


def get_secondary_feeds() -> list[tuple[str, str]]:
    cfg = _load_config()
    sources = cfg.get("signal_sources", {}).get("secondary", [])
    return [(s["name"], s["url"]) for s in sources if s.get("type") == "rss"]
