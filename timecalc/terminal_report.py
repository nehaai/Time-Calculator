"""Rich-formatted terminal report output for SoThatsWhereMyTimeWent."""

from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .models import DailyReport
from .reporter import format_duration


def _period_label(report: DailyReport) -> str:
    if report.period_type == "week":
        return "Weekly Report"
    elif report.period_type == "month":
        return "Monthly Report"
    return "SoThatsWhereMyTimeWent Report"


def print_report(report: DailyReport):
    """Print a formatted report to the terminal."""
    console = Console()

    # Header panel
    title = f"{_period_label(report)} — {report.date}"
    header = (
        f"[bold]Active:[/bold] {format_duration(report.total_active_seconds)}  |  "
        f"[bold]Idle:[/bold] {format_duration(report.total_idle_seconds)}  |  "
        f"[bold]Tracked:[/bold] {format_duration(report.total_tracked_seconds)}"
    )
    console.print(Panel(header, title=title, border_style="cyan"))

    if not report.apps:
        console.print("\n[dim]No activity recorded.[/dim]")
        return

    # Daily breakdown chart (for weekly/monthly only)
    if report.period_type in ("week", "month") and report.daily_breakdown:
        console.print()
        _print_daily_chart(console, report)

    # Application breakdown table
    console.print()
    app_table = Table(title="Application Breakdown", show_lines=False)
    app_table.add_column("Application", style="white", min_width=25)
    app_table.add_column("Time", style="green", justify="right", min_width=8)
    app_table.add_column("%", style="yellow", justify="right", min_width=5)
    app_table.add_column("Bar", style="cyan", min_width=20, no_wrap=True)

    for app in report.apps:
        pct = (app.total_seconds / report.total_active_seconds * 100) if report.total_active_seconds else 0
        bar_len = int(pct / 5)  # max 20 chars
        bar = "█" * bar_len
        app_table.add_row(
            app.app_name,
            format_duration(app.total_seconds),
            f"{pct:.0f}%",
            bar,
        )

    console.print(app_table)

    # Browser domain breakdown
    all_domains: dict[str, float] = {}
    for app in report.apps:
        if app.is_browser and app.domains:
            for domain, secs in app.domains.items():
                all_domains[domain] = all_domains.get(domain, 0) + secs

    if all_domains:
        console.print()
        total_browser = sum(all_domains.values())

        domain_table = Table(title="Browser Activity (by website)", show_lines=False)
        domain_table.add_column("Website", style="white", min_width=25)
        domain_table.add_column("Time", style="green", justify="right", min_width=8)
        domain_table.add_column("%", style="yellow", justify="right", min_width=5)
        domain_table.add_column("Bar", style="magenta", min_width=20, no_wrap=True)

        sorted_domains = sorted(all_domains.items(), key=lambda x: x[1], reverse=True)
        for domain, secs in sorted_domains:
            pct = (secs / total_browser * 100) if total_browser else 0
            bar_len = int(pct / 5)
            bar = "█" * bar_len
            domain_table.add_row(domain, format_duration(secs), f"{pct:.0f}%", bar)

        console.print(domain_table)

    console.print()


def _print_daily_chart(console: Console, report: DailyReport):
    """Print an ASCII bar chart showing active time per day."""
    if not report.daily_breakdown:
        return

    max_secs = max(d["active_seconds"] for d in report.daily_breakdown) or 1
    chart_width = 30

    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    lines = []

    for entry in report.daily_breakdown:
        day_date = datetime.strptime(entry["day"], "%Y-%m-%d")
        if report.period_type == "week":
            label = f"{day_names[day_date.weekday()]} {day_date.strftime('%d')}"
        else:
            label = day_date.strftime("%b %d")

        secs = entry["active_seconds"]
        bar_len = int((secs / max_secs) * chart_width) if max_secs else 0
        bar = "█" * bar_len
        time_str = format_duration(secs)
        lines.append(f"  {label:>6}  [cyan]{bar}[/cyan] {time_str}")

    chart_text = "\n".join(lines)
    console.print(Panel(chart_text, title="Daily Activity", border_style="green"))
