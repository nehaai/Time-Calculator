"""CLI entry point for SoThatsWhereMyTimeWent."""

import logging
import os
import sys
from datetime import date, timedelta

import click

from .config import PID_FILE, ensure_dirs


@click.group()
def cli():
    """SoThatsWhereMyTimeWent — macOS Laptop Time Tracker"""
    pass


@cli.command()
@click.option("--foreground", "-f", is_flag=True, help="Run in foreground (not as daemon)")
def start(foreground):
    """Start tracking your time."""
    ensure_dirs()

    if foreground:
        PID_FILE.write_text(str(os.getpid()))
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            stream=sys.stderr,
        )
        from .db import Database
        from .tracker import Tracker
        db = Database()
        tracker = Tracker(db)
        click.echo("Tracking started (foreground mode). Press Ctrl+C to stop.")
        try:
            tracker.start()
        finally:
            PID_FILE.unlink(missing_ok=True)
            db.close()
            click.echo("Tracking stopped.")
    else:
        from .daemon import read_pid, start_daemon
        existing = read_pid()
        if existing:
            click.echo(f"Tracker is already running (PID: {existing})")
            return
        pid = start_daemon()
        click.echo(f"Tracker started in background (PID: {pid})")


@cli.command()
def stop():
    """Stop the time tracker."""
    from .daemon import stop_daemon
    if stop_daemon():
        click.echo("Tracker stopped.")
    else:
        click.echo("Tracker is not running.")


@cli.command()
def status():
    """Show tracker status."""
    from .daemon import get_status
    from .db import Database
    st = get_status()
    if st:
        click.echo(f"Tracker is running (PID: {st['pid']})")
        db = Database()
        count = db.get_today_sample_count()
        db.close()
        click.echo(f"Samples collected today: {count}")
    else:
        click.echo("Tracker is not running.")


@cli.command()
@click.option("--date", "-d", "date_str", default=None, help="Date to report (YYYY-MM-DD, default: today)")
@click.option("--week", "-w", is_flag=True, help="Show this week's report (Mon-Sun)")
@click.option("--month", "-m", is_flag=True, help="Show this month's report")
@click.option("--html", "gen_html", is_flag=True, help="Generate HTML report and open in browser")
@click.option("--idle-threshold", default=300, type=int, help="Idle threshold in seconds (default: 300)")
def report(date_str, week, month, gen_html, idle_threshold):
    """Generate a time tracking report."""
    from datetime import datetime
    from .db import Database
    from .reporter import Reporter

    db = Database()
    reporter = Reporter(db, idle_threshold=idle_threshold)

    ref_date = None
    if date_str:
        ref_date = datetime.strptime(date_str, "%Y-%m-%d").date()

    if week:
        the_report = reporter.generate_weekly_report(ref_date)
    elif month:
        the_report = reporter.generate_monthly_report(ref_date)
    else:
        if date_str is None:
            date_str = date.today().isoformat()
        the_report = reporter.generate_daily_report(date_str)

    db.close()

    if the_report.total_tracked_seconds == 0:
        click.echo(f"No data for {the_report.date}.")
        return

    from .terminal_report import print_report
    print_report(the_report)

    if gen_html:
        from .html_report import generate_html_report
        import subprocess
        path = generate_html_report(the_report)
        click.echo(f"\nHTML report saved to: {path}")
        subprocess.run(["open", str(path)])


@cli.command()
@click.option("--port", "-p", default=7777, type=int, help="Port to serve on (default: 7777)")
@click.option("--idle-threshold", default=300, type=int, help="Idle threshold in seconds (default: 300)")
def live(port, idle_threshold):
    """Open a live dashboard that auto-refreshes every 30 seconds."""
    import webbrowser
    from .live_server import run_live_server

    url = f"http://127.0.0.1:{port}"
    click.echo(f"Live dashboard running at {url}")
    click.echo("Press Ctrl+C to stop.")
    webbrowser.open(url)

    try:
        run_live_server(port=port, idle_threshold=idle_threshold)
    except KeyboardInterrupt:
        click.echo("\nLive dashboard stopped.")


@cli.command()
@click.option("--install", is_flag=True, help="Install auto-start LaunchAgent")
@click.option("--uninstall", is_flag=True, help="Remove auto-start LaunchAgent")
def autostart(install, uninstall):
    """Manage auto-start on login via macOS LaunchAgent."""
    from .launchagent import install_launchagent, uninstall_launchagent
    if install:
        install_launchagent()
        click.echo("LaunchAgent installed. Tracker will start automatically on login.")
    elif uninstall:
        uninstall_launchagent()
        click.echo("LaunchAgent removed.")
    else:
        click.echo("Use --install or --uninstall.")


# ── Alerts ──

@cli.group()
def alert():
    """Manage usage alerts."""
    pass


@alert.command("add")
@click.option("--app", "app_name", default=None, help="App name to monitor (e.g. Slack)")
@click.option("--domain", "domain_name", default=None, help="Website domain to monitor (e.g. boardgamesarena.com)")
@click.option("--minutes", "-m", required=True, type=int, help="Alert after this many minutes of usage")
def alert_add(app_name, domain_name, minutes):
    """Add a new usage alert."""
    if not app_name and not domain_name:
        click.echo("Error: Specify --app or --domain")
        return
    if app_name and domain_name:
        click.echo("Error: Specify only one of --app or --domain")
        return
    from .db import Database
    db = Database()
    if app_name:
        alert_id = db.add_alert("app", app_name, minutes)
        click.echo(f"Alert #{alert_id} added: notify after {minutes}m on app '{app_name}'")
    else:
        alert_id = db.add_alert("domain", domain_name, minutes)
        click.echo(f"Alert #{alert_id} added: notify after {minutes}m on '{domain_name}'")
    db.close()


@alert.command("list")
def alert_list():
    """List all alerts."""
    from .db import Database
    db = Database()
    alerts = db.list_alerts()
    db.close()
    if not alerts:
        click.echo("No alerts configured. Use 'timecalc alert add' to create one.")
        return
    click.echo(f"\n{'ID':<4} {'Type':<7} {'Target':<30} {'Limit':<8} {'Enabled':<9} {'Last Fired'}")
    click.echo("-" * 78)
    for a in alerts:
        enabled = "Yes" if a["enabled"] else "No"
        fired = a["last_fired"] or "-"
        click.echo(f"{a['id']:<4} {a['target_type']:<7} {a['target_name']:<30} {a['threshold']}m{'':<4} {enabled:<9} {fired}")
    click.echo()


@alert.command("remove")
@click.argument("alert_id", type=int)
def alert_remove(alert_id):
    """Remove an alert by ID."""
    from .db import Database
    db = Database()
    if db.remove_alert(alert_id):
        click.echo(f"Alert #{alert_id} removed.")
    else:
        click.echo(f"Alert #{alert_id} not found.")
    db.close()


@alert.command("enable")
@click.argument("alert_id", type=int)
def alert_enable(alert_id):
    """Enable an alert by ID."""
    from .db import Database
    db = Database()
    if db.set_alert_enabled(alert_id, True):
        click.echo(f"Alert #{alert_id} enabled.")
    else:
        click.echo(f"Alert #{alert_id} not found.")
    db.close()


@alert.command("disable")
@click.argument("alert_id", type=int)
def alert_disable(alert_id):
    """Disable an alert by ID."""
    from .db import Database
    db = Database()
    if db.set_alert_enabled(alert_id, False):
        click.echo(f"Alert #{alert_id} disabled.")
    else:
        click.echo(f"Alert #{alert_id} not found.")
    db.close()


# ── Categories ──

@cli.group()
def category():
    """Manage app/domain categories."""
    pass


@category.command("init")
def category_init():
    """Initialize default categories."""
    from .db import Database
    db = Database()
    db.init_default_categories()
    db.close()
    click.echo("Default categories initialized.")


@category.command("list")
def category_list():
    """List all categories and their rules."""
    from .db import Database
    db = Database()
    cats = db.list_categories()
    rules = db.get_category_rules()
    db.close()

    if not cats:
        click.echo("No categories. Run 'timecalc category init' to set up defaults.")
        return

    rules_by_cat = {}
    for r in rules:
        rules_by_cat.setdefault(r["category_name"], []).append(r)

    for cat in cats:
        click.echo(f"\n[{cat['name']}]")
        cat_rules = rules_by_cat.get(cat["name"], [])
        for r in cat_rules:
            click.echo(f"  {r['rule_type']}: {r['pattern']}")
    click.echo()


@category.command("add")
@click.argument("name")
def category_add(name):
    """Add a new category."""
    from .db import Database
    db = Database()
    cat_id = db.add_category(name)
    db.close()
    click.echo(f"Category '{name}' created (ID: {cat_id}).")


@category.command("map")
@click.argument("category_name")
@click.option("--app", "app_name", default=None, help="App name to add")
@click.option("--domain", "domain_name", default=None, help="Domain to add")
def category_map(category_name, app_name, domain_name):
    """Map an app or domain to a category."""
    if not app_name and not domain_name:
        click.echo("Error: Specify --app or --domain")
        return
    from .db import Database
    db = Database()
    cats = {c["name"]: c["id"] for c in db.list_categories()}
    if category_name not in cats:
        click.echo(f"Category '{category_name}' not found.")
        db.close()
        return
    cat_id = cats[category_name]
    if app_name:
        db.add_category_rule(cat_id, "app", app_name)
        click.echo(f"Mapped app '{app_name}' -> {category_name}")
    if domain_name:
        db.add_category_rule(cat_id, "domain", domain_name)
        click.echo(f"Mapped domain '{domain_name}' -> {category_name}")
    db.close()


@category.command("summary")
@click.option("--date", "-d", "date_str", default=None)
def category_summary(date_str):
    """Show time by category for today."""
    from .db import Database
    from .reporter import format_duration
    db = Database()
    db.init_default_categories()
    if not date_str:
        date_str = date.today().isoformat()
    summary = db.query_category_summary(date_str)
    db.close()

    if not summary:
        click.echo("No data.")
        return
    total = sum(c["total_seconds"] for c in summary)
    click.echo(f"\nCategory breakdown for {date_str}:")
    click.echo(f"{'Category':<20} {'Time':<10} {'%':<6}")
    click.echo("-" * 36)
    for c in summary:
        pct = (c["total_seconds"] / total * 100) if total else 0
        click.echo(f"{c['category']:<20} {format_duration(c['total_seconds']):<10} {pct:.0f}%")
    click.echo()


# ── Goals ──

@cli.group()
def goal():
    """Manage daily goals."""
    pass


@goal.command("add")
@click.option("--type", "goal_type", type=click.Choice(["daily_total", "category", "app", "domain"]),
              default="daily_total", help="Goal type")
@click.option("--target", default=None, help="Target name (category/app/domain)")
@click.option("--minutes", "-m", required=True, type=int, help="Target minutes")
def goal_add(goal_type, target, minutes):
    """Add a daily goal."""
    if goal_type != "daily_total" and not target:
        click.echo("Error: --target required for non-daily_total goals")
        return
    from .db import Database
    db = Database()
    gid = db.add_goal(goal_type, target, minutes)
    db.close()
    hours = minutes // 60
    mins = minutes % 60
    time_str = f"{hours}h {mins}m" if hours else f"{mins}m"
    if goal_type == "daily_total":
        click.echo(f"Goal #{gid}: {time_str} total daily active time")
    else:
        click.echo(f"Goal #{gid}: {time_str} on {goal_type} '{target}'")


@goal.command("list")
def goal_list():
    """List all goals with today's progress."""
    from .db import Database
    from .reporter import format_duration
    db = Database()
    goals = db.list_goals()
    today_str = date.today().isoformat()
    if not goals:
        click.echo("No goals set. Use 'timecalc goal add' to create one.")
        db.close()
        return

    click.echo(f"\n{'ID':<4} {'Type':<13} {'Target':<20} {'Progress':<16} {'Status'}")
    click.echo("-" * 70)
    for g in goals:
        progress = db.check_goal_progress(g, today_str)
        bar_len = progress["pct"] // 5
        bar = "#" * bar_len + "-" * (20 - bar_len)
        status = "Done!" if progress["pct"] >= 100 else f"{progress['pct']}%"
        target = g["target"] or "all"
        click.echo(
            f"{g['id']:<4} {g['goal_type']:<13} {target:<20} "
            f"{format_duration(progress['current_minutes'] * 60)}/{format_duration(g['minutes'] * 60):<6} {status}"
        )
    db.close()
    click.echo()


@goal.command("remove")
@click.argument("goal_id", type=int)
def goal_remove(goal_id):
    """Remove a goal."""
    from .db import Database
    db = Database()
    if db.remove_goal(goal_id):
        click.echo(f"Goal #{goal_id} removed.")
    else:
        click.echo(f"Goal #{goal_id} not found.")
    db.close()


# ── Projects ──

@cli.group()
def project():
    """Manage project tracking."""
    pass


@project.command("add")
@click.argument("name")
@click.option("--color", default="#3b82f6", help="Color hex code")
def project_add(name, color):
    """Create a new project."""
    from .db import Database
    db = Database()
    pid = db.add_project(name, color)
    db.close()
    click.echo(f"Project '{name}' created (ID: {pid}).")


@project.command("map")
@click.argument("project_name")
@click.option("--app", "app_name", default=None)
@click.option("--domain", "domain_name", default=None)
def project_map(project_name, app_name, domain_name):
    """Map an app or domain to a project."""
    if not app_name and not domain_name:
        click.echo("Error: Specify --app or --domain")
        return
    from .db import Database
    db = Database()
    projects = {p["name"]: p["id"] for p in db.list_projects()}
    if project_name not in projects:
        click.echo(f"Project '{project_name}' not found.")
        db.close()
        return
    pid = projects[project_name]
    if app_name:
        db.add_project_rule(pid, "app", app_name)
        click.echo(f"Mapped app '{app_name}' -> {project_name}")
    if domain_name:
        db.add_project_rule(pid, "domain", domain_name)
        click.echo(f"Mapped domain '{domain_name}' -> {project_name}")
    db.close()


@project.command("list")
def project_list():
    """List all projects."""
    from .db import Database
    db = Database()
    projects = db.list_projects()
    rules = db.get_project_rules()
    db.close()
    if not projects:
        click.echo("No projects. Use 'timecalc project add' to create one.")
        return
    rules_by_proj = {}
    for r in rules:
        rules_by_proj.setdefault(r["project_name"], []).append(r)
    for p in projects:
        click.echo(f"\n[{p['name']}] ({p['color']})")
        for r in rules_by_proj.get(p["name"], []):
            click.echo(f"  {r['rule_type']}: {r['pattern']}")
    click.echo()


@project.command("summary")
@click.option("--date", "-d", "date_str", default=None)
def project_summary(date_str):
    """Show time by project for today."""
    from .db import Database
    from .reporter import format_duration
    db = Database()
    if not date_str:
        date_str = date.today().isoformat()
    summary = db.query_project_summary(date_str)
    db.close()
    if not summary:
        click.echo("No project data for this day.")
        return
    click.echo(f"\nProject breakdown for {date_str}:")
    for p in summary:
        click.echo(f"  {p['project']}: {format_duration(p['total_seconds'])}")
    click.echo()


# ── Focus Mode ──

@cli.group()
def focus():
    """Focus mode — block distracting apps/sites."""
    pass


@focus.command("start")
@click.option("--minutes", "-m", default=25, type=int, help="Focus duration in minutes")
@click.option("--block-app", multiple=True, help="App to block (can repeat)")
@click.option("--block-domain", multiple=True, help="Domain to block (can repeat)")
def focus_start(minutes, block_app, block_domain):
    """Start a focus session."""
    from .db import Database
    db = Database()
    existing = db.get_active_focus_session()
    if existing:
        click.echo("A focus session is already active!")
        db.close()
        return
    sid = db.start_focus_session(minutes, list(block_app), list(block_domain))
    db.close()
    click.echo(f"Focus session started ({minutes}m). Session #{sid}")
    if block_app:
        click.echo(f"Blocked apps: {', '.join(block_app)}")
    if block_domain:
        click.echo(f"Blocked domains: {', '.join(block_domain)}")


@focus.command("stop")
def focus_stop():
    """Stop the active focus session."""
    from .db import Database
    db = Database()
    session = db.get_active_focus_session()
    if not session:
        click.echo("No active focus session.")
        db.close()
        return
    db.end_focus_session(session["id"])
    db.close()
    click.echo("Focus session ended.")


@focus.command("status")
def focus_status():
    """Show current focus session status."""
    from datetime import datetime
    from .db import Database
    from .reporter import format_duration
    db = Database()
    session = db.get_active_focus_session()
    db.close()
    if not session:
        click.echo("No active focus session.")
        return
    start = datetime.fromisoformat(session["start_time"])
    elapsed = (datetime.now() - start).total_seconds() / 60
    remaining = max(0, session["duration_minutes"] - elapsed)
    click.echo(f"Focus session active: {format_duration(elapsed * 60)} elapsed, {format_duration(remaining * 60)} remaining")
    if session["blocked_apps"]:
        click.echo(f"Blocked apps: {', '.join(session['blocked_apps'])}")
    if session["blocked_domains"]:
        click.echo(f"Blocked domains: {', '.join(session['blocked_domains'])}")


# ── Pomodoro ──

@cli.group()
def pomodoro():
    """Pomodoro timer."""
    pass


@pomodoro.command("start")
@click.option("--work", default=25, type=int, help="Work duration in minutes")
@click.option("--break", "break_min", default=5, type=int, help="Break duration in minutes")
def pomo_start(work, break_min):
    """Start a pomodoro work session."""
    from .db import Database
    db = Database()
    existing = db.get_active_pomodoro()
    if existing:
        click.echo("A pomodoro session is already active!")
        db.close()
        return
    sid = db.start_pomodoro(work, break_min)
    db.close()
    click.echo(f"Pomodoro started: {work}m work + {break_min}m break. Session #{sid}")


@pomodoro.command("stop")
def pomo_stop():
    """Cancel the active pomodoro."""
    from .db import Database
    db = Database()
    pomo = db.get_active_pomodoro()
    if not pomo:
        click.echo("No active pomodoro.")
        db.close()
        return
    db.cancel_pomodoro(pomo["id"])
    db.close()
    click.echo("Pomodoro cancelled.")


@pomodoro.command("status")
def pomo_status():
    """Show current pomodoro status."""
    from datetime import datetime
    from .db import Database
    from .reporter import format_duration
    db = Database()
    pomo = db.get_active_pomodoro()
    if not pomo:
        # Show today's stats
        today_pomos = db.get_today_pomodoros()
        completed = sum(1 for p in today_pomos if p["completed"] and p["session_type"] == "work")
        click.echo(f"No active pomodoro. Completed today: {completed}")
        db.close()
        return
    start = datetime.fromisoformat(pomo["start_time"])
    elapsed = (datetime.now() - start).total_seconds() / 60
    remaining = max(0, pomo["duration_minutes"] - elapsed)
    click.echo(f"Pomodoro ({pomo['session_type']}): {format_duration(remaining * 60)} remaining")
    db.close()


# ── Export ──

@cli.command("export")
@click.option("--date", "-d", "date_str", default=None, help="Date (YYYY-MM-DD)")
@click.option("--week", "-w", is_flag=True, help="Export this week")
@click.option("--month", "-m", is_flag=True, help="Export this month")
@click.option("--raw", is_flag=True, help="Export raw samples")
def export_cmd(date_str, week, month, raw):
    """Export data to CSV."""
    from .db import Database
    from .export import export_daily_csv, export_range_csv, export_raw_csv
    from .reporter import get_week_range, get_month_range

    db = Database()
    if not date_str:
        date_str = date.today().isoformat()

    if raw:
        path = export_raw_csv(db, date_str)
    elif week:
        start, end = get_week_range()
        path = export_range_csv(db, start, end, "week")
    elif month:
        start, end = get_month_range()
        path = export_range_csv(db, start, end, "month")
    else:
        path = export_daily_csv(db, date_str)

    db.close()
    click.echo(f"Exported to: {path}")


# ── Productivity ──

@cli.command()
@click.option("--date", "-d", "date_str", default=None)
def score(date_str):
    """Show your productivity score for today."""
    from .db import Database
    from .productivity import calculate_productivity_score
    db = Database()
    db.init_default_categories()
    if not date_str:
        date_str = date.today().isoformat()
    result = calculate_productivity_score(db, date_str)
    db.close()

    click.echo(f"\nProductivity Score: {result['score']}/100 — {result['rating']}")
    click.echo(f"  Productive: {result['productive_display']}")
    click.echo(f"  Distraction: {result['distraction_display']}")
    click.echo(f"  Neutral: {result['neutral_display']}")
    click.echo()


# ── Insights ──

@cli.command()
@click.option("--week", "-w", is_flag=True, help="Weekly insights")
@click.option("--month", "-m", is_flag=True, help="Monthly insights")
def insights(week, month):
    """Get AI-style insights about your usage patterns."""
    from .db import Database
    from .insights import generate_daily_insights, generate_weekly_insights, generate_monthly_insights
    db = Database()
    if week:
        items = generate_weekly_insights(db)
        click.echo("\nWeekly Insights:")
    elif month:
        items = generate_monthly_insights(db)
        click.echo("\nMonthly Insights:")
    else:
        items = generate_daily_insights(db)
        click.echo("\nToday's Insights:")
    db.close()
    for item in items:
        click.echo(f"  * {item}")
    click.echo()


# ── Streaks ──

@cli.command()
def streaks():
    """Show your tracking streaks."""
    from .db import Database
    db = Database()
    all_streaks = db.list_streaks()
    db.close()

    if not all_streaks:
        click.echo("No streaks yet. Keep tracking daily to build them!")
        return
    click.echo("\nStreaks:")
    for s in all_streaks:
        target = f" ({s['target']})" if s["target"] else ""
        click.echo(f"  {s['streak_type']}{target}: {s['current']} days (best: {s['best']})")
    click.echo()


# ── Comparison ──

@cli.command()
@click.option("--weeks", is_flag=True, help="Compare this week vs last week")
@click.option("--months", is_flag=True, help="Compare this month vs last month")
def compare(weeks, months):
    """Compare time periods side by side."""
    from .db import Database
    from .reporter import format_duration, get_week_range, get_month_range
    db = Database()

    if months:
        today = date.today()
        c_start, c_end = get_month_range(today)
        prev_month = today.replace(day=1) - timedelta(days=1)
        p_start, p_end = get_month_range(prev_month)
        label_c, label_p = "This Month", "Last Month"
    else:
        today = date.today()
        c_start, c_end = get_week_range(today)
        p_start, p_end = get_week_range(today - timedelta(weeks=1))
        label_c, label_p = "This Week", "Last Week"

    data = db.query_comparison(c_start, c_end, p_start, p_end)
    db.close()

    c_active = data["current"]["totals"]["total_active"] or 0
    p_active = data["previous"]["totals"]["total_active"] or 0

    click.echo(f"\n{'':>20} {label_p:>15} {label_c:>15} {'Change':>10}")
    click.echo("-" * 65)
    click.echo(f"{'Active Time':>20} {format_duration(p_active):>15} {format_duration(c_active):>15}", nl=False)
    if p_active > 0:
        change = ((c_active - p_active) / p_active) * 100
        sign = "+" if change > 0 else ""
        click.echo(f" {sign}{change:.0f}%")
    else:
        click.echo("  --")

    # Top apps comparison
    click.echo(f"\n{'Top Apps':>20}")
    c_apps = {a["app_name"]: a["total_seconds"] for a in data["current"]["apps"]}
    p_apps = {a["app_name"]: a["total_seconds"] for a in data["previous"]["apps"]}
    all_apps = set(list(c_apps.keys())[:5] + list(p_apps.keys())[:5])

    for app in sorted(all_apps, key=lambda a: c_apps.get(a, 0), reverse=True)[:8]:
        c_secs = c_apps.get(app, 0)
        p_secs = p_apps.get(app, 0)
        change_str = ""
        if p_secs > 0:
            change = ((c_secs - p_secs) / p_secs) * 100
            sign = "+" if change > 0 else ""
            change_str = f" {sign}{change:.0f}%"
        click.echo(f"{app:>20} {format_duration(p_secs):>15} {format_duration(c_secs):>15}{change_str}")
    click.echo()


# ── Heatmap ──

@cli.command()
@click.option("--date", "-d", "date_str", default=None)
def heatmap(date_str):
    """Show an hourly activity heatmap for a day."""
    from .db import Database
    from .reporter import format_duration
    db = Database()
    if not date_str:
        date_str = date.today().isoformat()
    hourly = db.query_hourly_breakdown(date_str)
    db.close()

    if not hourly:
        click.echo("No data for this day.")
        return

    max_secs = max(h["active_seconds"] for h in hourly) or 1
    click.echo(f"\nActivity Heatmap — {date_str}")
    click.echo(f"{'Hour':>5}  {'Activity':40}")
    click.echo("-" * 50)

    hour_map = {h["hour"]: h["active_seconds"] for h in hourly}
    for h in range(24):
        secs = hour_map.get(h, 0)
        bar_len = int((secs / max_secs) * 30) if max_secs else 0
        intensity = secs / max_secs if max_secs else 0
        if intensity > 0.75:
            block = "#"
        elif intensity > 0.5:
            block = "="
        elif intensity > 0.25:
            block = "-"
        elif intensity > 0:
            block = "."
        else:
            block = " "
        bar = block * bar_len
        time_str = format_duration(secs) if secs > 0 else ""
        click.echo(f"{h:>2}:00  {bar:<30} {time_str}")
    click.echo()


# ── PDF Report ──

@cli.command("pdf")
@click.option("--week", "-w", is_flag=True, help="Generate weekly PDF")
@click.option("--month", "-m", is_flag=True, help="Generate monthly PDF")
def pdf(week, month):
    """Generate a PDF report."""
    from .db import Database
    from .pdf_report import generate_pdf_report
    db = Database()
    period = "week" if week else "month" if month else "day"
    path = generate_pdf_report(db, period)
    db.close()
    if path:
        click.echo(f"Report saved to: {path}")
    else:
        click.echo("No data to generate report.")


# ── Team ──

@cli.command()
def team():
    """Export a shareable team snapshot."""
    from .db import Database
    from .team import export_team_json
    db = Database()
    path = export_team_json(db)
    db.close()
    click.echo(f"Team snapshot exported to: {path}")


# ── Calendar ──

@cli.command()
@click.option("--date", "-d", "date_str", default=None)
def calendar(date_str):
    """Show calendar events alongside your activity."""
    from .db import Database
    from .calendar_integration import get_calendar_with_usage
    from .reporter import format_duration
    db = Database()
    data = get_calendar_with_usage(db, date_str)
    db.close()

    click.echo(f"\nCalendar + Activity — {data['date']}")
    click.echo(f"Total active: {data['total_active']}")

    if data["events"]:
        click.echo("\nCalendar Events:")
        for e in data["events"]:
            click.echo(f"  {e['start']} - {e['end']}: {e['title']}")
    else:
        click.echo("\nNo calendar events found.")

    click.echo("\nHourly Activity:")
    max_secs = max((h["active_seconds"] for h in data["hourly_activity"]), default=1) or 1
    for h in data["hourly_activity"]:
        if h["active_seconds"] > 0:
            bar_len = int(h["active_seconds"] / max_secs * 20)
            bar = "#" * bar_len
            click.echo(f"  {h['hour']:>2}:00  {bar:<20} {format_duration(h['active_seconds'])}")
    click.echo()


# ── Menubar ──

@cli.command()
@click.option("--interval", default=60, type=int, help="Update interval in seconds")
def menubar(interval):
    """Launch the menubar widget."""
    from .db import Database
    from .menubar import run_menubar_daemon
    db = Database()
    run_menubar_daemon(db, update_interval=interval)


# ── Email ──

@cli.group()
def email():
    """Email reports."""
    pass


@email.command("setup")
@click.option("--host", required=True, help="SMTP host (e.g. smtp.gmail.com)")
@click.option("--port", default=587, type=int, help="SMTP port (default: 587)")
@click.option("--user", required=True, help="SMTP username")
@click.option("--password", required=True, help="SMTP password or app password")
@click.option("--from-email", "from_email", default=None, help="From address (defaults to user)")
def email_setup(host, port, user, password, from_email):
    """Configure email SMTP settings."""
    from .email_report import save_smtp_config
    config = {
        "smtp_host": host,
        "smtp_port": str(port),
        "smtp_user": user,
        "smtp_password": password,
        "from_email": from_email or user,
    }
    save_smtp_config(config)
    click.echo("Email settings saved.")


@email.command("send")
@click.argument("to_email")
@click.option("--day", "period", flag_value="day", default=True, help="Send today's report")
@click.option("--week", "period", flag_value="week", help="Send weekly report")
@click.option("--month", "period", flag_value="month", help="Send monthly report")
@click.option("--no-csv", is_flag=True, help="Don't attach CSV")
def email_send(to_email, period, no_csv):
    """Send a report to an email address."""
    from .email_report import send_report_email
    result = send_report_email(to_email, period=period, attach_csv=not no_csv)
    click.echo(result)


@cli.command()
@click.option("--port", "-p", default=7777, type=int, help="Dashboard port")
@click.option("--idle-threshold", default=300, type=int, help="Idle threshold in seconds")
def app(port, idle_threshold):
    """Launch the native desktop app (no browser needed)."""
    from .app import main as app_main
    app_main(port=port, idle_threshold=idle_threshold)


def main():
    cli()


if __name__ == "__main__":
    main()
