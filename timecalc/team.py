"""Team dashboard — shareable, anonymized stats via a simple JSON API."""

import json
import hashlib
import platform
from datetime import date

from .db import Database
from .reporter import format_duration, get_week_range


def get_machine_id() -> str:
    """Generate a stable, anonymous ID for this machine."""
    raw = platform.node() + platform.machine()
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def generate_team_snapshot(db: Database, idle_threshold: float = 300) -> dict:
    """Generate a shareable snapshot of today's stats (no sensitive data)."""
    today_str = date.today().isoformat()
    totals = db.query_day_totals(today_str, idle_threshold)
    apps = db.query_app_summary(today_str, idle_threshold)

    week_start, week_end = get_week_range()
    week_totals = db.query_range_totals(week_start, week_end, idle_threshold)

    # Only share app names + time, no URLs or titles
    top_apps = [
        {"app": a["app_name"], "time": format_duration(a["total_seconds"])}
        for a in apps[:5]
    ]

    return {
        "member_id": get_machine_id(),
        "date": today_str,
        "today_active": format_duration(totals["total_active"] or 0),
        "today_active_seconds": totals["total_active"] or 0,
        "week_active": format_duration(week_totals["total_active"] or 0),
        "week_active_seconds": week_totals["total_active"] or 0,
        "top_apps": top_apps,
        "app_count": len(apps),
    }


def export_team_json(db: Database, output_path: str = None, idle_threshold: float = 300) -> str:
    """Export team snapshot to a JSON file."""
    from .config import DATA_DIR
    snapshot = generate_team_snapshot(db, idle_threshold)
    if not output_path:
        output_path = str(DATA_DIR / "team-snapshot.json")
    with open(output_path, "w") as f:
        json.dump(snapshot, f, indent=2)
    return output_path
