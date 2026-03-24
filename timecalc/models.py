"""Data models for SoThatsWhereMyTimeWent."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ActivitySample:
    """One poll tick of data, ready to insert into the database."""
    timestamp: datetime
    app_name: str
    is_browser: bool = False
    tab_url: str | None = None
    tab_title: str | None = None
    tab_domain: str | None = None
    is_idle: bool = False
    idle_seconds: float = 0.0


@dataclass
class AppSummary:
    """Aggregated time for one application in a report."""
    app_name: str
    total_seconds: float
    is_browser: bool = False
    domains: dict[str, float] = field(default_factory=dict)  # domain -> seconds


@dataclass
class DailyReport:
    """Complete report for a single day or date range."""
    date: str  # YYYY-MM-DD or label like "Mar 3 – Mar 9, 2026"
    total_active_seconds: float
    total_idle_seconds: float
    total_tracked_seconds: float
    apps: list[AppSummary] = field(default_factory=list)
    # For weekly/monthly reports
    period_type: str = "day"  # "day", "week", or "month"
    start_date: str | None = None  # YYYY-MM-DD
    end_date: str | None = None  # YYYY-MM-DD
    daily_breakdown: list[dict] = field(default_factory=list)  # [{day, active_seconds}]
