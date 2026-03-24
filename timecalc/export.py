"""CSV/Excel export for SoThatsWhereMyTimeWent."""

import csv
from datetime import date, datetime
from pathlib import Path

from .config import EXPORT_DIR, ensure_dirs
from .db import Database
from .reporter import format_duration, get_week_range, get_month_range


def export_daily_csv(db: Database, date_str: str, idle_threshold: float = 300) -> Path:
    """Export a daily report to CSV."""
    ensure_dirs()
    path = EXPORT_DIR / f"timecalc-{date_str}.csv"

    apps = db.query_app_summary(date_str, idle_threshold)
    domains = db.query_domain_summary(date_str, idle_threshold)
    totals = db.query_day_totals(date_str, idle_threshold)

    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SoThatsWhereMyTimeWent Export", date_str])
        w.writerow([])

        # Totals
        w.writerow(["Summary"])
        w.writerow(["Active Time", format_duration(totals["total_active"])])
        w.writerow(["Idle Time", format_duration(totals["total_idle"])])
        w.writerow(["Total Tracked", format_duration(totals["total_tracked"])])
        w.writerow([])

        # Apps
        w.writerow(["Application Breakdown"])
        w.writerow(["Application", "Time (seconds)", "Time (formatted)", "Percentage"])
        total_active = totals["total_active"] or 1
        for app in apps:
            pct = app["total_seconds"] / total_active * 100
            w.writerow([app["app_name"], app["total_seconds"], format_duration(app["total_seconds"]), f"{pct:.1f}%"])
        w.writerow([])

        # Domains
        if domains:
            w.writerow(["Browser Activity"])
            w.writerow(["Website", "Time (seconds)", "Time (formatted)", "Percentage"])
            total_browser = sum(d["total_seconds"] for d in domains) or 1
            for d in domains:
                pct = d["total_seconds"] / total_browser * 100
                w.writerow([d["tab_domain"], d["total_seconds"], format_duration(d["total_seconds"]), f"{pct:.1f}%"])

    return path


def export_range_csv(db: Database, start_date: str, end_date: str, label: str,
                     idle_threshold: float = 300) -> Path:
    """Export a range report to CSV."""
    ensure_dirs()
    path = EXPORT_DIR / f"timecalc-{label}-{start_date}.csv"

    apps = db.query_range_app_summary(start_date, end_date, idle_threshold)
    domains = db.query_range_domain_summary(start_date, end_date, idle_threshold)
    totals = db.query_range_totals(start_date, end_date, idle_threshold)
    daily = db.query_range_daily_breakdown(start_date, end_date, idle_threshold)

    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SoThatsWhereMyTimeWent Export", f"{start_date} to {end_date}"])
        w.writerow([])

        w.writerow(["Summary"])
        w.writerow(["Active Time", format_duration(totals["total_active"])])
        w.writerow(["Idle Time", format_duration(totals["total_idle"])])
        w.writerow(["Total Tracked", format_duration(totals["total_tracked"])])
        w.writerow([])

        # Daily breakdown
        w.writerow(["Daily Breakdown"])
        w.writerow(["Date", "Active (seconds)", "Active (formatted)"])
        for day in daily:
            w.writerow([day["day"], day["active_seconds"], format_duration(day["active_seconds"])])
        w.writerow([])

        # Apps
        w.writerow(["Application Breakdown"])
        w.writerow(["Application", "Time (seconds)", "Time (formatted)", "Percentage"])
        total_active = totals["total_active"] or 1
        for app in apps:
            pct = app["total_seconds"] / total_active * 100
            w.writerow([app["app_name"], app["total_seconds"], format_duration(app["total_seconds"]), f"{pct:.1f}%"])
        w.writerow([])

        if domains:
            w.writerow(["Browser Activity"])
            w.writerow(["Website", "Time (seconds)", "Time (formatted)", "Percentage"])
            total_browser = sum(d["total_seconds"] for d in domains) or 1
            for d in domains:
                pct = d["total_seconds"] / total_browser * 100
                w.writerow([d["tab_domain"], d["total_seconds"], format_duration(d["total_seconds"]), f"{pct:.1f}%"])

    return path


def export_raw_csv(db: Database, date_str: str) -> Path:
    """Export raw activity samples for a day."""
    ensure_dirs()
    path = EXPORT_DIR / f"timecalc-raw-{date_str}.csv"

    rows = db.conn.execute(
        "SELECT * FROM activity WHERE date(timestamp) = ? ORDER BY timestamp",
        (date_str,),
    ).fetchall()

    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "app_name", "is_browser", "tab_url", "tab_title", "tab_domain", "is_idle", "idle_seconds"])
        for row in rows:
            r = dict(row)
            w.writerow([r["timestamp"], r["app_name"], r["is_browser"],
                        r["tab_url"] or "", r["tab_title"] or "", r["tab_domain"] or "",
                        r["is_idle"], r["idle_seconds"]])

    return path
