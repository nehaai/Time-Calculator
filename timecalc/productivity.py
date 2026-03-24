"""Productivity score calculator for SoThatsWhereMyTimeWent."""

from .db import Database
from .reporter import format_duration


# Categories considered "productive"
PRODUCTIVE_CATEGORIES = {"Work"}
# Categories considered "distracting"
DISTRACTION_CATEGORIES = {"Social", "Entertainment", "Shopping"}
# Neutral categories don't count either way
NEUTRAL_CATEGORIES = {"Communication", "Browsing", "Utilities", "News", "Other"}


def calculate_productivity_score(db: Database, date_str: str, idle_threshold: float = 300) -> dict:
    """Calculate a productivity score (0-100) for a given day."""
    cat_summary = db.query_category_summary(date_str, idle_threshold)
    totals = db.query_day_totals(date_str, idle_threshold)

    productive_seconds = 0
    distraction_seconds = 0
    neutral_seconds = 0
    total_active = totals["total_active"] or 0

    for cat in cat_summary:
        name = cat["category"]
        secs = cat["total_seconds"]
        if name in PRODUCTIVE_CATEGORIES:
            productive_seconds += secs
        elif name in DISTRACTION_CATEGORIES:
            distraction_seconds += secs
        else:
            neutral_seconds += secs

    # Score: 100 if all productive, 0 if all distraction
    # Neutral time is weighted at 50%
    weighted = productive_seconds + (neutral_seconds * 0.5)
    scored_total = productive_seconds + distraction_seconds + neutral_seconds
    score = int((weighted / scored_total * 100)) if scored_total else 0
    score = max(0, min(100, score))

    # Rating based on score
    if score >= 80:
        rating = "Excellent"
        emoji = "fire"
    elif score >= 60:
        rating = "Good"
        emoji = "check"
    elif score >= 40:
        rating = "Fair"
        emoji = "neutral"
    elif score >= 20:
        rating = "Needs Improvement"
        emoji = "warning"
    else:
        rating = "Low"
        emoji = "red"

    return {
        "score": score,
        "rating": rating,
        "emoji": emoji,
        "productive_seconds": productive_seconds,
        "distraction_seconds": distraction_seconds,
        "neutral_seconds": neutral_seconds,
        "total_active": total_active,
        "productive_display": format_duration(productive_seconds),
        "distraction_display": format_duration(distraction_seconds),
        "neutral_display": format_duration(neutral_seconds),
        "categories": cat_summary,
    }


def calculate_range_productivity(db: Database, start_date: str, end_date: str, idle_threshold: float = 300) -> dict:
    """Calculate productivity for a date range."""
    cat_summary = db.query_range_category_summary(start_date, end_date, idle_threshold)
    totals = db.query_range_totals(start_date, end_date, idle_threshold)

    productive_seconds = 0
    distraction_seconds = 0
    neutral_seconds = 0

    for cat in cat_summary:
        name = cat["category"]
        secs = cat["total_seconds"]
        if name in PRODUCTIVE_CATEGORIES:
            productive_seconds += secs
        elif name in DISTRACTION_CATEGORIES:
            distraction_seconds += secs
        else:
            neutral_seconds += secs

    weighted = productive_seconds + (neutral_seconds * 0.5)
    scored_total = productive_seconds + distraction_seconds + neutral_seconds
    score = int((weighted / scored_total * 100)) if scored_total else 0
    score = max(0, min(100, score))

    if score >= 80:
        rating = "Excellent"
    elif score >= 60:
        rating = "Good"
    elif score >= 40:
        rating = "Fair"
    else:
        rating = "Needs Improvement"

    return {
        "score": score,
        "rating": rating,
        "productive_seconds": productive_seconds,
        "distraction_seconds": distraction_seconds,
        "neutral_seconds": neutral_seconds,
        "productive_display": format_duration(productive_seconds),
        "distraction_display": format_duration(distraction_seconds),
        "categories": cat_summary,
    }
