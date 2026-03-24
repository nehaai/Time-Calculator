"""Report aggregation for SoThatsWhereMyTimeWent."""

from datetime import date, datetime, timedelta

from .db import Database
from .models import AppSummary, DailyReport


def format_duration(seconds: float) -> str:
    """Convert seconds to human-readable format like '2h 15m' or '45s'."""
    if seconds < 60:
        return f"{int(seconds)}s"
    minutes = int(seconds) // 60
    hours = minutes // 60
    mins = minutes % 60
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _format_date_range(start: str, end: str) -> str:
    """Format a date range like 'Mar 3 – Mar 9, 2026'."""
    s = datetime.strptime(start, "%Y-%m-%d")
    e = datetime.strptime(end, "%Y-%m-%d")
    if s.month == e.month:
        return f"{s.strftime('%b %d')} – {e.strftime('%d')}, {e.year}"
    return f"{s.strftime('%b %d')} – {e.strftime('%b %d')}, {e.year}"


def get_week_range(ref_date: date | None = None) -> tuple[str, str]:
    """Return (start, end) ISO dates for the week containing ref_date (Mon–Sun)."""
    if ref_date is None:
        ref_date = date.today()
    start = ref_date - timedelta(days=ref_date.weekday())  # Monday
    end = start + timedelta(days=6)  # Sunday
    return start.isoformat(), end.isoformat()


def get_month_range(ref_date: date | None = None) -> tuple[str, str]:
    """Return (start, end) ISO dates for the month containing ref_date."""
    if ref_date is None:
        ref_date = date.today()
    start = ref_date.replace(day=1)
    # Last day of month
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1, day=1) - timedelta(days=1)
    else:
        end = start.replace(month=start.month + 1, day=1) - timedelta(days=1)
    return start.isoformat(), end.isoformat()


class Reporter:
    def __init__(self, db: Database, idle_threshold: float = 300):
        self.db = db
        self.idle_threshold = idle_threshold

    def generate_daily_report(self, date_str: str) -> DailyReport:
        """Generate a complete daily report."""
        totals = self.db.query_day_totals(date_str, self.idle_threshold)
        app_rows = self.db.query_app_summary(date_str, self.idle_threshold)
        apps = self._build_apps(app_rows, period_type="day", date_str=date_str)

        return DailyReport(
            date=date_str,
            total_active_seconds=totals["total_active"] or 0,
            total_idle_seconds=totals["total_idle"] or 0,
            total_tracked_seconds=totals["total_tracked"] or 0,
            apps=apps,
            period_type="day",
            start_date=date_str,
            end_date=date_str,
        )

    def generate_weekly_report(self, ref_date: date | None = None) -> DailyReport:
        """Generate a report for the week containing ref_date."""
        start, end = get_week_range(ref_date)
        return self._generate_range_report(start, end, "week")

    def generate_monthly_report(self, ref_date: date | None = None) -> DailyReport:
        """Generate a report for the month containing ref_date."""
        start, end = get_month_range(ref_date)
        return self._generate_range_report(start, end, "month")

    def _generate_range_report(self, start: str, end: str, period_type: str) -> DailyReport:
        """Generate a report for a date range."""
        totals = self.db.query_range_totals(start, end, self.idle_threshold)
        app_rows = self.db.query_range_app_summary(start, end, self.idle_threshold)
        apps = self._build_apps(app_rows, period_type="range", start_date=start, end_date=end)
        daily = self.db.query_range_daily_breakdown(start, end, self.idle_threshold)

        label = _format_date_range(start, end)

        return DailyReport(
            date=label,
            total_active_seconds=totals["total_active"] or 0,
            total_idle_seconds=totals["total_idle"] or 0,
            total_tracked_seconds=totals["total_tracked"] or 0,
            apps=apps,
            period_type=period_type,
            start_date=start,
            end_date=end,
            daily_breakdown=daily,
        )

    def _build_apps(self, app_rows, *, period_type, date_str=None, start_date=None, end_date=None) -> list[AppSummary]:
        """Build AppSummary list with domain breakdowns."""
        apps = []
        for row in app_rows:
            app = AppSummary(
                app_name=row["app_name"],
                total_seconds=row["total_seconds"],
                is_browser=bool(row["is_browser"]),
            )
            if app.is_browser:
                if period_type == "day" and date_str:
                    domain_rows = self.db.query_domain_summary_for_app(
                        date_str, app.app_name, self.idle_threshold
                    )
                else:
                    domain_rows = self.db.query_range_domain_for_app(
                        start_date, end_date, app.app_name, self.idle_threshold
                    )
                app.domains = {r["tab_domain"]: r["total_seconds"] for r in domain_rows}
            apps.append(app)
        return apps
