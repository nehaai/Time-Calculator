"""Google Calendar integration for SoThatsWhereMyTimeWent — overlay events with usage data."""

import json
import subprocess
from datetime import date, datetime
from pathlib import Path

from .config import DATA_DIR
from .db import Database
from .reporter import format_duration


CALENDAR_CACHE = DATA_DIR / "calendar_events.json"


def get_macos_calendar_events(date_str: str) -> list[dict]:
    """Get calendar events from macOS Calendar app via AppleScript."""
    target_date = datetime.strptime(date_str, "%Y-%m-%d")
    day_start = target_date.strftime("%B %d, %Y 12:00:00 AM")
    day_end = target_date.strftime("%B %d, %Y 11:59:59 PM")

    script = f'''
    set eventList to {{}}
    tell application "Calendar"
        repeat with cal in calendars
            set evts to (every event of cal whose start date >= date "{day_start}" and start date <= date "{day_end}")
            repeat with evt in evts
                set eventInfo to (summary of evt) & "|" & ((start date of evt) as string) & "|" & ((end date of evt) as string)
                set end of eventList to eventInfo
            end repeat
        end repeat
    end tell
    set AppleScript's text item delimiters to "\\n"
    return eventList as string
    '''

    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            return []

        events = []
        for line in result.stdout.strip().split("\n"):
            if not line.strip():
                continue
            parts = line.split("|")
            if len(parts) >= 3:
                events.append({
                    "title": parts[0].strip(),
                    "start": parts[1].strip(),
                    "end": parts[2].strip(),
                })
        return events
    except Exception:
        return []


def get_calendar_with_usage(db: Database, date_str: str = None,
                            idle_threshold: float = 300) -> dict:
    """Get calendar events overlaid with actual app usage for each time block."""
    if not date_str:
        date_str = date.today().isoformat()

    events = get_macos_calendar_events(date_str)
    totals = db.query_day_totals(date_str, idle_threshold)
    hourly = db.query_hourly_breakdown(date_str, idle_threshold)

    # Build hour map
    hour_map = {h["hour"]: h["active_seconds"] for h in hourly}
    hours = [{"hour": h, "active_seconds": hour_map.get(h, 0)} for h in range(24)]

    return {
        "date": date_str,
        "events": events,
        "hourly_activity": hours,
        "total_active": format_duration(totals["total_active"] or 0),
    }
