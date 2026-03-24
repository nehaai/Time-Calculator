"""HTML report generation for SoThatsWhereMyTimeWent."""

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from .config import REPORT_DIR, ensure_dirs
from .models import DailyReport
from .reporter import format_duration

TEMPLATE_DIR = Path(__file__).parent / "templates"

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _period_label(report: DailyReport) -> str:
    if report.period_type == "week":
        return "Weekly Report"
    elif report.period_type == "month":
        return "Monthly Report"
    return "SoThatsWhereMyTimeWent Report"


def _safe_filename(report: DailyReport) -> str:
    """Generate a safe filename from the report."""
    if report.period_type == "day":
        return f"report-{report.date}.html"
    prefix = report.period_type
    start = report.start_date or "unknown"
    return f"report-{prefix}-{start}.html"


def generate_html_report(report: DailyReport, output_path: Path | None = None) -> Path:
    """Generate an HTML report file and return its path."""
    ensure_dirs()

    if output_path is None:
        output_path = REPORT_DIR / _safe_filename(report)

    # Build template data
    total_active = report.total_active_seconds or 1

    apps = []
    for app in report.apps:
        pct = app.total_seconds / total_active * 100
        apps.append({
            "name": app.app_name,
            "time": format_duration(app.total_seconds),
            "pct": f"{pct:.0f}",
        })

    # Aggregate all browser domains
    all_domains: dict[str, float] = {}
    for app in report.apps:
        if app.is_browser and app.domains:
            for domain, secs in app.domains.items():
                all_domains[domain] = all_domains.get(domain, 0) + secs

    total_browser = sum(all_domains.values()) or 1
    domains = []
    for domain, secs in sorted(all_domains.items(), key=lambda x: x[1], reverse=True):
        pct = secs / total_browser * 100
        domains.append({
            "domain": domain,
            "time": format_duration(secs),
            "pct": f"{pct:.0f}",
        })

    # Build daily breakdown for weekly/monthly
    daily_breakdown = []
    if report.daily_breakdown:
        max_secs = max(d["active_seconds"] for d in report.daily_breakdown) or 1
        for entry in report.daily_breakdown:
            day_date = datetime.strptime(entry["day"], "%Y-%m-%d")
            if report.period_type == "week":
                label = f"{DAY_NAMES[day_date.weekday()]} {day_date.strftime('%d')}"
            else:
                label = day_date.strftime("%b %d")
            secs = entry["active_seconds"]
            pct = (secs / max_secs * 100) if max_secs else 0
            daily_breakdown.append({
                "label": label,
                "time": format_duration(secs),
                "pct": round(pct),
            })

    # Render template
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    template = env.get_template("report.html")
    html = template.render(
        report=report,
        period_label=_period_label(report),
        active_time=format_duration(report.total_active_seconds),
        idle_time=format_duration(report.total_idle_seconds),
        tracked_time=format_duration(report.total_tracked_seconds),
        apps=apps,
        domains=domains,
        daily_breakdown=daily_breakdown,
    )

    output_path.write_text(html)
    return output_path


def render_report_html(report: DailyReport) -> str:
    """Render a report to HTML string without writing to disk."""
    total_active = report.total_active_seconds or 1

    apps = []
    for app in report.apps:
        pct = app.total_seconds / total_active * 100
        apps.append({
            "name": app.app_name,
            "time": format_duration(app.total_seconds),
            "pct": f"{pct:.0f}",
        })

    all_domains: dict[str, float] = {}
    for app in report.apps:
        if app.is_browser and app.domains:
            for domain, secs in app.domains.items():
                all_domains[domain] = all_domains.get(domain, 0) + secs

    total_browser = sum(all_domains.values()) or 1
    domains = []
    for domain, secs in sorted(all_domains.items(), key=lambda x: x[1], reverse=True):
        pct = secs / total_browser * 100
        domains.append({
            "domain": domain,
            "time": format_duration(secs),
            "pct": f"{pct:.0f}",
        })

    daily_breakdown = []
    if report.daily_breakdown:
        max_secs = max(d["active_seconds"] for d in report.daily_breakdown) or 1
        for entry in report.daily_breakdown:
            day_date = datetime.strptime(entry["day"], "%Y-%m-%d")
            if report.period_type == "week":
                label = f"{DAY_NAMES[day_date.weekday()]} {day_date.strftime('%d')}"
            else:
                label = day_date.strftime("%b %d")
            secs = entry["active_seconds"]
            pct = (secs / max_secs * 100) if max_secs else 0
            daily_breakdown.append({
                "label": label,
                "time": format_duration(secs),
                "pct": round(pct),
            })

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    template = env.get_template("report.html")
    return template.render(
        report=report,
        period_label=_period_label(report),
        active_time=format_duration(report.total_active_seconds),
        idle_time=format_duration(report.total_idle_seconds),
        tracked_time=format_duration(report.total_tracked_seconds),
        apps=apps,
        domains=domains,
        daily_breakdown=daily_breakdown,
    )
