"""AI-style insights generator for SoThatsWhereMyTimeWent (local, no API needed)."""

from datetime import date, timedelta

from .db import Database
from .reporter import format_duration, get_week_range, get_month_range


def generate_daily_insights(db: Database, date_str: str = None, idle_threshold: float = 300) -> list[str]:
    """Generate insights for a day compared to recent history."""
    if not date_str:
        date_str = date.today().isoformat()

    insights = []
    today_totals = db.query_day_totals(date_str, idle_threshold)
    today_active = today_totals["total_active"] or 0

    if today_active == 0:
        return ["No activity recorded for this day."]

    # Compare to yesterday
    ref = date.fromisoformat(date_str)
    yesterday_str = (ref - timedelta(days=1)).isoformat()
    yesterday_totals = db.query_day_totals(yesterday_str, idle_threshold)
    yesterday_active = yesterday_totals["total_active"] or 0

    if yesterday_active > 0:
        diff_pct = ((today_active - yesterday_active) / yesterday_active) * 100
        if diff_pct > 20:
            insights.append(f"You were {abs(diff_pct):.0f}% more active today than yesterday ({format_duration(today_active)} vs {format_duration(yesterday_active)}).")
        elif diff_pct < -20:
            insights.append(f"Activity dropped {abs(diff_pct):.0f}% compared to yesterday ({format_duration(today_active)} vs {format_duration(yesterday_active)}).")

    # Top app change
    today_apps = db.query_app_summary(date_str, idle_threshold)
    yesterday_apps = db.query_app_summary(yesterday_str, idle_threshold)
    if today_apps and yesterday_apps:
        today_top = today_apps[0]["app_name"]
        yesterday_top = yesterday_apps[0]["app_name"]
        if today_top != yesterday_top:
            insights.append(f"Your most-used app shifted from {yesterday_top} to {today_top}.")

    # Biggest time sink
    if today_apps:
        top = today_apps[0]
        pct = (top["total_seconds"] / today_active * 100) if today_active else 0
        if pct > 50:
            insights.append(f"{top['app_name']} dominated your day at {pct:.0f}% of active time ({format_duration(top['total_seconds'])}).")

    # Browser vs app ratio
    browser_seconds = sum(a["total_seconds"] for a in today_apps if a["is_browser"])
    app_seconds = sum(a["total_seconds"] for a in today_apps if not a["is_browser"])
    if browser_seconds > 0 and app_seconds > 0:
        if browser_seconds > app_seconds * 2:
            insights.append(f"You spent 2x more time in browsers ({format_duration(browser_seconds)}) than native apps ({format_duration(app_seconds)}).")
        elif app_seconds > browser_seconds * 2:
            insights.append(f"Heavy native app usage today — {format_duration(app_seconds)} in apps vs {format_duration(browser_seconds)} in browsers.")

    # Domain insights
    domains = db.query_domain_summary(date_str, idle_threshold)
    if domains:
        top_domain = domains[0]
        if top_domain["total_seconds"] > 1800:
            insights.append(f"You spent {format_duration(top_domain['total_seconds'])} on {top_domain['tab_domain']} — your most visited site today.")

    return insights if insights else ["Steady day — no major changes in your activity patterns."]


def generate_weekly_insights(db: Database, ref_date: date = None, idle_threshold: float = 300) -> list[str]:
    """Generate insights for the current week vs previous week."""
    this_start, this_end = get_week_range(ref_date)
    prev_ref = (ref_date or date.today()) - timedelta(weeks=1)
    prev_start, prev_end = get_week_range(prev_ref)

    insights = []

    this_totals = db.query_range_totals(this_start, this_end, idle_threshold)
    prev_totals = db.query_range_totals(prev_start, prev_end, idle_threshold)

    this_active = this_totals["total_active"] or 0
    prev_active = prev_totals["total_active"] or 0

    if this_active == 0:
        return ["No activity recorded this week yet."]

    # Week-over-week comparison
    if prev_active > 0:
        diff_pct = ((this_active - prev_active) / prev_active) * 100
        direction = "more" if diff_pct > 0 else "less"
        insights.append(
            f"You were {abs(diff_pct):.0f}% {direction} active this week "
            f"({format_duration(this_active)} vs {format_duration(prev_active)} last week)."
        )

    # Most productive day
    daily = db.query_range_daily_breakdown(this_start, this_end, idle_threshold)
    if daily:
        best_day = max(daily, key=lambda d: d["active_seconds"])
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        best_date = date.fromisoformat(best_day["day"])
        insights.append(
            f"Your most productive day was {day_names[best_date.weekday()]} "
            f"with {format_duration(best_day['active_seconds'])} of active time."
        )

        # Least productive day
        worst_day = min(daily, key=lambda d: d["active_seconds"])
        if worst_day["day"] != best_day["day"]:
            worst_date = date.fromisoformat(worst_day["day"])
            insights.append(
                f"Lightest day was {day_names[worst_date.weekday()]} "
                f"with {format_duration(worst_day['active_seconds'])}."
            )

    # App changes week-over-week
    this_apps = db.query_range_app_summary(this_start, this_end, idle_threshold)
    prev_apps = db.query_range_app_summary(prev_start, prev_end, idle_threshold)

    if this_apps and prev_apps:
        prev_app_map = {a["app_name"]: a["total_seconds"] for a in prev_apps}
        for app in this_apps[:3]:
            prev_secs = prev_app_map.get(app["app_name"], 0)
            if prev_secs > 0:
                change = ((app["total_seconds"] - prev_secs) / prev_secs) * 100
                if abs(change) > 30:
                    direction = "up" if change > 0 else "down"
                    insights.append(
                        f"{app['app_name']} usage is {direction} {abs(change):.0f}% from last week "
                        f"({format_duration(app['total_seconds'])} vs {format_duration(prev_secs)})."
                    )

    # Average daily active time
    if daily:
        avg_seconds = sum(d["active_seconds"] for d in daily) / len(daily)
        insights.append(f"Average daily active time: {format_duration(avg_seconds)}.")

    return insights if insights else ["Steady week — your patterns are consistent."]


def generate_monthly_insights(db: Database, ref_date: date = None, idle_threshold: float = 300) -> list[str]:
    """Generate monthly insights."""
    this_start, this_end = get_month_range(ref_date)

    insights = []
    totals = db.query_range_totals(this_start, this_end, idle_threshold)
    active = totals["total_active"] or 0

    if active == 0:
        return ["No activity recorded this month."]

    insights.append(f"Total active time this month: {format_duration(active)}.")

    daily = db.query_range_daily_breakdown(this_start, this_end, idle_threshold)
    if daily:
        avg = sum(d["active_seconds"] for d in daily) / len(daily)
        insights.append(f"Averaging {format_duration(avg)} per day over {len(daily)} tracked days.")

        # Busiest vs quietest
        best = max(daily, key=lambda d: d["active_seconds"])
        worst = min(daily, key=lambda d: d["active_seconds"])
        insights.append(
            f"Busiest day: {best['day']} ({format_duration(best['active_seconds'])}). "
            f"Quietest: {worst['day']} ({format_duration(worst['active_seconds'])})."
        )

    # Top apps for month
    apps = db.query_range_app_summary(this_start, this_end, idle_threshold)
    if apps:
        top3 = ", ".join(f"{a['app_name']} ({format_duration(a['total_seconds'])})" for a in apps[:3])
        insights.append(f"Top apps: {top3}.")

    return insights
