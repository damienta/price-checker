"""Whether alerts go to Discord: data/settings.json, changed with /stop and /start.

    {"notifications": false, "paused_until": "2026-12-22T09:00:00+00:00"}

While notifications are off, checks still run and the website still updates; only the
Discord posts stop. With `paused_until`, they come back on by themselves after that time.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

FILE = "settings.json"
DEFAULTS: dict[str, Any] = {"notifications": True, "paused_until": None}


def load(base: Path) -> dict[str, Any]:
    path = base / FILE
    if not path.exists():
        return dict(DEFAULTS)
    return {**DEFAULTS, **json.loads(path.read_text(encoding="utf-8"))}


def save(base: Path, settings: dict[str, Any]) -> None:
    (base / FILE).write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def notifications_on(settings: dict[str, Any], now: datetime) -> bool:
    if settings.get("notifications", True):
        return True
    until = settings.get("paused_until")
    return bool(until) and now >= datetime.fromisoformat(until)


def pause(base: Path, now: datetime, days: float | None) -> dict[str, Any]:
    """Turn notifications off, for `days` or until /start when None."""
    until = (now + timedelta(days=days)).isoformat(timespec="seconds") if days else None
    settings = {**load(base), "notifications": False, "paused_until": until}
    save(base, settings)
    return settings


def resume(base: Path) -> dict[str, Any]:
    settings = {**load(base), "notifications": True, "paused_until": None}
    save(base, settings)
    return settings
