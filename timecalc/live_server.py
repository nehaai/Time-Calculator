"""Live dashboard server for SoThatsWhereMyTimeWent — homepage + per-day/week/month reports + all features."""

import json
import re
from datetime import date, datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from jinja2 import Environment, FileSystemLoader

from .config import ensure_dirs, get_resource_path
from .daemon import read_pid
from .db import Database
from .html_report import render_report_html
from .reporter import Reporter, format_duration, get_week_range, get_month_range

TEMPLATE_DIR = get_resource_path("templates")
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Shared CSS/nav used by all custom pages
NAV_HTML = '''
<div class="nav">
  <a href="/">&larr; Dashboard</a>
  <a href="/week"{week_active}>Week</a>
  <a href="/month"{month_active}>Month</a>
  <a href="/alerts"{alerts_active}>Alerts</a>
  <a href="/categories"{cat_active}>Categories</a>
  <a href="/goals"{goals_active}>Goals</a>
  <a href="/projects"{proj_active}>Projects</a>
  <a href="/productivity"{prod_active}>Score</a>
  <a href="/insights"{ins_active}>Insights</a>
  <a href="/heatmap"{heat_active}>Heatmap</a>
  <a href="/compare"{comp_active}>Compare</a>
  <a href="/pomodoro"{pomo_active}>Pomodoro</a>
  <a href="/focus"{focus_active}>Focus</a>
  <a href="/streaks"{streak_active}>Streaks</a>
  <a href="/export"{exp_active}>Export</a>
  <a href="/email"{email_active}>Email</a>
</div>
'''

BASE_CSS = '''
* { margin:0; padding:0; box-sizing:border-box; }
body { background:#f0f4f8; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
       color:#0f172a; padding:80px 20px 40px; }
.nav { position:fixed;top:0;left:0;right:0;background:#f0f4f8;border-bottom:1px solid #e2e8f0;
        padding:10px 20px;display:flex;align-items:center;gap:14px;z-index:100;
        box-shadow:0 1px 3px rgba(0,0,0,0.06); overflow-x:auto; }
.nav a { color:#64748b;text-decoration:none;font-size:0.8rem;white-space:nowrap; }
.nav a:first-child { color:#2563eb;font-weight:600;font-size:0.85rem; }
.nav a.active { color:#2563eb;font-weight:600; }
h1 { text-align:center;margin-bottom:24px;font-size:1.5rem; }
.container { max-width:800px;margin:0 auto; }
.card { background:#fff;border-radius:12px;padding:20px;margin-bottom:16px;
         box-shadow:0 1px 3px rgba(0,0,0,0.08); }
.summary-cards { display:flex;gap:12px;margin-bottom:24px;flex-wrap:wrap; }
.stat-card { background:#fff;border:1px solid #e2e8f0;border-radius:12px;
             padding:16px 20px;flex:1;min-width:120px;box-shadow:0 1px 3px rgba(0,0,0,0.06); }
.stat-card .label { color:#94a3b8;font-size:0.75rem;text-transform:uppercase;letter-spacing:0.5px; }
.stat-card .value { font-size:1.5rem;font-weight:700;color:#0f172a;margin-top:2px; }
.stat-card.highlight .value { color:#2563eb; }
.badge { font-size:0.7rem;padding:2px 8px;border-radius:12px;font-weight:500; }
.badge-app { background:#dbeafe;color:#1e40af; }
.badge-domain { background:#fce7f3;color:#be185d; }
.badge-fired { background:#fee2e2;color:#dc2626; }
.badge-ok { background:#dcfce7;color:#166534; }
.badge-disabled { background:#f1f5f9;color:#94a3b8; }
.bar-bg { background:#f1f5f9;border-radius:4px;height:8px;margin:8px 0; }
.bar-fill { height:8px;border-radius:4px;transition:width 0.3s; }
.bar-safe { background:#22c55e; }
.bar-warn { background:#f59e0b; }
.bar-over { background:#ef4444; }
.bar-blue { background:linear-gradient(90deg,#3b82f6,#06b6d4); }
.bar-purple { background:linear-gradient(90deg,#8b5cf6,#a855f7); }
.meta { color:#64748b;font-size:0.85rem; }
.actions { display:flex;gap:8px;margin-top:12px;align-items:center;flex-wrap:wrap; }
.btn { border:none;border-radius:6px;padding:5px 12px;font-size:0.8rem;cursor:pointer;
        font-family:inherit;transition:all 0.15s; }
.btn:hover { opacity:0.85; }
.btn-primary { background:#2563eb;color:#fff; }
.btn-delete { background:#fee2e2;color:#dc2626; }
.btn-toggle { background:#e0f2fe;color:#0369a1; }
.btn-edit { background:#f0fdf4;color:#166534; }
.btn-save { background:#2563eb;color:#fff; }
.btn-cancel { background:#f1f5f9;color:#64748b; }
.empty { text-align:center;color:#94a3b8;padding:40px 20px; }
table { width:100%;border-collapse:collapse;margin-bottom:20px; }
th { text-align:left;padding:10px 12px;color:#94a3b8;font-weight:500;font-size:0.8rem;
     text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0; }
td { padding:10px 12px;border-bottom:1px solid #f1f5f9;font-size:0.9rem; }
tr:hover { background:#f8fafc; }
.form-row { display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px; }
.form-row select, .form-row input { padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;
                                     font-size:0.85rem;font-family:inherit; }
.form-row input[type="text"] { flex:1;min-width:150px; }
.form-row input[type="number"] { width:80px;text-align:center; }
.insight-item { padding:12px 16px;background:#f8fafc;border-radius:8px;margin-bottom:8px;
                border-left:3px solid #3b82f6;font-size:0.9rem;line-height:1.5; }
.score-circle { width:120px;height:120px;border-radius:50%;display:flex;align-items:center;
                justify-content:center;flex-direction:column;margin:0 auto 20px;
                font-size:2rem;font-weight:700; }
.heatmap-grid { display:grid;grid-template-columns:50px repeat(24,1fr);gap:2px;margin:20px 0; }
.heatmap-cell { aspect-ratio:1;border-radius:3px;display:flex;align-items:center;
                justify-content:center;font-size:0.6rem;color:#fff; }
.heatmap-label { display:flex;align-items:center;font-size:0.75rem;color:#64748b;padding-right:4px;justify-content:flex-end; }
.hour-label { font-size:0.65rem;color:#94a3b8;text-align:center; }
footer { text-align:center;color:#94a3b8;font-size:0.75rem;margin-top:40px;padding-top:20px;border-top:1px solid #e2e8f0; }
'''


def _nav(active=""):
    """Generate nav with active page highlighted."""
    replacements = {
        "week_active": "", "month_active": "", "alerts_active": "",
        "cat_active": "", "goals_active": "", "proj_active": "",
        "prod_active": "", "ins_active": "", "heat_active": "",
        "comp_active": "", "pomo_active": "", "focus_active": "",
        "streak_active": "", "exp_active": "", "email_active": "",
    }
    key = f"{active}_active"
    if key in replacements:
        replacements[key] = ' class="active"'
    return NAV_HTML.format(**replacements)


def _page(title, body, active=""):
    return f'''<!DOCTYPE html>
<html><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>SoThatsWhereMyTimeWent — {title}</title>
<style>{BASE_CSS}</style>
</head><body>
{_nav(active)}
<h1>{title}</h1>
<div class="container">{body}</div>
<footer>SoThatsWhereMyTimeWent — All data stored locally at ~/.timecalc</footer>
</body></html>'''


class DashboardHandler(BaseHTTPRequestHandler):
    idle_threshold = 300

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        qs = parse_qs(urlparse(self.path).query)
        try:
            if path == "/":
                self._serve_home()
            elif path == "/week":
                self._serve_report("week")
            elif path == "/month":
                self._serve_report("month")
            elif path == "/alerts":
                self._serve_alerts()
            elif path == "/categories":
                self._serve_categories()
            elif path == "/goals":
                self._serve_goals()
            elif path == "/projects":
                self._serve_projects()
            elif path == "/productivity":
                self._serve_productivity(qs.get("date", [None])[0])
            elif path == "/insights":
                self._serve_insights(qs.get("period", ["day"])[0])
            elif path == "/heatmap":
                self._serve_heatmap(qs.get("date", [None])[0])
            elif path == "/compare":
                self._serve_compare(qs.get("period", ["week"])[0], qs)
            elif path == "/pomodoro":
                self._serve_pomodoro()
            elif path == "/focus":
                self._serve_focus()
            elif path == "/streaks":
                self._serve_streaks()
            elif path == "/export":
                self._serve_export()
            elif path == "/calendar":
                self._serve_calendar(qs.get("date", [None])[0])
            elif path == "/email":
                msg = qs.get("msg", [None])[0]
                self._serve_email(msg)
            elif path == "/team":
                self._serve_team()
            elif re.match(r"^/day/\d{4}-\d{2}-\d{2}$", path):
                date_str = path.split("/day/")[1]
                self._serve_report("day", date_str)
            elif path == "/api/export":
                self._handle_export(qs)
            else:
                self._send(404, "Not found")
        except Exception as e:
            self._send(500, f"Error: {e}")

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8")
        params = parse_qs(body)

        try:
            if path == "/alerts/add":
                self._handle_alert_add(params)
            elif path == "/alerts/delete":
                self._handle_alert_delete(params)
            elif path == "/alerts/toggle":
                self._handle_alert_toggle(params)
            elif path == "/alerts/edit":
                self._handle_alert_edit(params)
            elif path == "/goals/add":
                self._handle_goal_add(params)
            elif path == "/goals/delete":
                self._handle_goal_delete(params)
            elif path == "/categories/add":
                self._handle_category_add(params)
            elif path == "/categories/map":
                self._handle_category_map(params)
            elif path == "/categories/init":
                self._handle_category_init()
            elif path == "/projects/add":
                self._handle_project_add(params)
            elif path == "/projects/map":
                self._handle_project_map(params)
            elif path == "/projects/delete":
                self._handle_project_delete(params)
            elif path == "/pomodoro/start":
                self._handle_pomodoro_start(params)
            elif path == "/pomodoro/stop":
                self._handle_pomodoro_stop()
            elif path == "/focus/start":
                self._handle_focus_start(params)
            elif path == "/focus/stop":
                self._handle_focus_stop()
            elif path == "/email/setup":
                self._handle_email_setup(params)
            elif path == "/email/send":
                self._handle_email_send(params)
            elif path == "/email/delete-config":
                self._handle_email_delete_config()
            elif path == "/email/add-recipient":
                self._handle_add_recipient(params)
            elif path == "/email/remove-recipient":
                self._handle_remove_recipient(params)
            else:
                self._send(404, "Not found")
        except Exception as e:
            self._send(500, f"Error: {e}")

    # ── POST handlers ──

    def _handle_alert_add(self, params):
        target_type = params.get("target_type", ["domain"])[0]
        target_name = params.get("target_name", [""])[0].strip()
        threshold = int(params.get("threshold", ["30"])[0])
        if target_name and threshold > 0:
            db = Database()
            db.add_alert(target_type, target_name, threshold)
            db.close()
        self._redirect("/alerts")

    def _handle_alert_delete(self, params):
        alert_id = int(params.get("id", ["0"])[0])
        if alert_id:
            db = Database()
            db.remove_alert(alert_id)
            db.close()
        self._redirect("/alerts")

    def _handle_alert_toggle(self, params):
        alert_id = int(params.get("id", ["0"])[0])
        enabled = params.get("enabled", ["1"])[0] == "1"
        if alert_id:
            db = Database()
            db.set_alert_enabled(alert_id, enabled)
            db.close()
        self._redirect("/alerts")

    def _handle_alert_edit(self, params):
        alert_id = int(params.get("id", ["0"])[0])
        threshold = int(params.get("threshold", ["0"])[0])
        if alert_id and threshold > 0:
            db = Database()
            db.update_alert_threshold(alert_id, threshold)
            db.close()
        self._redirect("/alerts")

    def _handle_goal_add(self, params):
        goal_type = params.get("goal_type", ["daily_total"])[0]
        target = params.get("target", [""])[0].strip() or None
        minutes = int(params.get("minutes", ["60"])[0])
        if minutes > 0:
            db = Database()
            db.add_goal(goal_type, target, minutes)
            db.close()
        self._redirect("/goals")

    def _handle_goal_delete(self, params):
        goal_id = int(params.get("id", ["0"])[0])
        if goal_id:
            db = Database()
            db.remove_goal(goal_id)
            db.close()
        self._redirect("/goals")

    def _handle_category_add(self, params):
        name = params.get("name", [""])[0].strip()
        if name:
            db = Database()
            db.add_category(name)
            db.close()
        self._redirect("/categories")

    def _handle_category_map(self, params):
        cat_id = int(params.get("category_id", ["0"])[0])
        rule_type = params.get("rule_type", ["app"])[0]
        pattern = params.get("pattern", [""])[0].strip()
        if cat_id and pattern:
            db = Database()
            db.add_category_rule(cat_id, rule_type, pattern)
            db.close()
        self._redirect("/categories")

    def _handle_category_init(self):
        db = Database()
        db.init_default_categories()
        db.close()
        self._redirect("/categories")

    def _handle_project_add(self, params):
        name = params.get("name", [""])[0].strip()
        color = params.get("color", ["#3b82f6"])[0]
        if name:
            db = Database()
            db.add_project(name, color)
            db.close()
        self._redirect("/projects")

    def _handle_project_map(self, params):
        project_id = int(params.get("project_id", ["0"])[0])
        rule_type = params.get("rule_type", ["app"])[0]
        pattern = params.get("pattern", [""])[0].strip()
        if project_id and pattern:
            db = Database()
            db.add_project_rule(project_id, rule_type, pattern)
            db.close()
        self._redirect("/projects")

    def _handle_project_delete(self, params):
        project_id = int(params.get("id", ["0"])[0])
        if project_id:
            db = Database()
            db.remove_project(project_id)
            db.close()
        self._redirect("/projects")

    def _handle_pomodoro_start(self, params):
        work = int(params.get("work", ["25"])[0])
        brk = int(params.get("break", ["5"])[0])
        db = Database()
        if not db.get_active_pomodoro():
            db.start_pomodoro(work, brk)
        db.close()
        self._redirect("/pomodoro")

    def _handle_pomodoro_stop(self):
        db = Database()
        pomo = db.get_active_pomodoro()
        if pomo:
            db.cancel_pomodoro(pomo["id"])
        db.close()
        self._redirect("/pomodoro")

    def _handle_focus_start(self, params):
        minutes = int(params.get("minutes", ["25"])[0])
        blocked_apps = [a.strip() for a in params.get("blocked_apps", [""])[0].split(",") if a.strip()]
        blocked_domains = [d.strip() for d in params.get("blocked_domains", [""])[0].split(",") if d.strip()]
        db = Database()
        if not db.get_active_focus_session():
            db.start_focus_session(minutes, blocked_apps, blocked_domains)
        db.close()
        self._redirect("/focus")

    def _handle_focus_stop(self):
        db = Database()
        session = db.get_active_focus_session()
        if session:
            db.end_focus_session(session["id"])
        db.close()
        self._redirect("/focus")

    def _handle_email_setup(self, params):
        from .email_report import save_smtp_config
        config = {
            "smtp_host": params.get("smtp_host", [""])[0].strip(),
            "smtp_port": params.get("smtp_port", ["587"])[0].strip(),
            "smtp_user": params.get("smtp_user", [""])[0].strip(),
            "smtp_password": params.get("smtp_password", [""])[0].strip(),
            "from_email": params.get("from_email", [""])[0].strip(),
        }
        if config["smtp_host"]:
            save_smtp_config(config)
        self._redirect("/email?msg=Settings+saved!")

    def _handle_email_send(self, params):
        from urllib.parse import quote
        from .email_report import send_report_email
        to_email = params.get("to_email", [""])[0].strip()
        period = params.get("period", ["day"])[0]
        attach_csv = params.get("attach_csv", ["0"])[0] == "1"
        if to_email:
            result = send_report_email(to_email, period=period, attach_csv=attach_csv)
        else:
            result = "Please enter a recipient email."
        self._redirect(f"/email?msg={quote(result)}")

    def _handle_email_delete_config(self):
        from .email_report import delete_smtp_config
        delete_smtp_config()
        self._redirect("/email?msg=Email+configuration+removed.")

    def _handle_add_recipient(self, params):
        from .email_report import add_recipient
        email_addr = params.get("email", [""])[0].strip()
        name = params.get("name", [""])[0].strip()
        if email_addr:
            add_recipient(email_addr, name)
        self._redirect("/email?msg=Recipient+added!")

    def _handle_remove_recipient(self, params):
        from .email_report import remove_recipient
        email_addr = params.get("email", [""])[0].strip()
        if email_addr:
            remove_recipient(email_addr)
        self._redirect("/email?msg=Recipient+removed.")

    def _handle_export(self, qs):
        export_type = qs.get("type", ["day"])[0]
        date_str = qs.get("date", [date.today().isoformat()])[0]
        from .export import export_daily_csv, export_range_csv, export_raw_csv
        db = Database()
        if export_type == "week":
            start, end = get_week_range()
            path = export_range_csv(db, start, end, "week")
        elif export_type == "month":
            start, end = get_month_range()
            path = export_range_csv(db, start, end, "month")
        elif export_type == "raw":
            path = export_raw_csv(db, date_str)
        else:
            path = export_daily_csv(db, date_str)
        db.close()

        # Serve file for download
        content = path.read_text()
        self.send_response(200)
        self.send_header("Content-Type", "text/csv")
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def _redirect(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    # ── Page renderers ──

    def _serve_home(self):
        db = Database()
        tracked = db.query_all_tracked_dates(self.idle_threshold)
        today_str = date.today().isoformat()

        days = []
        max_active = max((d["total_active"] for d in tracked), default=1) or 1
        prev_month = None

        for row in tracked:
            day_date = datetime.strptime(row["day"], "%Y-%m-%d")
            month_key = day_date.strftime("%Y-%m")
            show_month_label = month_key != prev_month
            prev_month = month_key

            top_app = db.query_top_app_for_date(row["day"], self.idle_threshold)
            bar_pct = (row["total_active"] / max_active * 100) if max_active else 0

            days.append({
                "date": row["day"],
                "display_day": day_date.strftime("%b %d"),
                "weekday": DAY_NAMES[day_date.weekday()],
                "active_time": format_duration(row["total_active"] or 0),
                "app_count": row["app_count"],
                "top_app": top_app,
                "bar_pct": f"{bar_pct:.0f}",
                "is_today": row["day"] == today_str,
                "show_month_label": show_month_label,
                "month_label": f"{MONTH_NAMES[day_date.month]} {day_date.year}",
            })

        today_totals = db.query_day_totals(today_str, self.idle_threshold)
        week_start, week_end = get_week_range()
        week_totals = db.query_range_totals(week_start, week_end, self.idle_threshold)
        month_start, month_end = get_month_range()
        month_totals = db.query_range_totals(month_start, month_end, self.idle_threshold)
        is_running = read_pid() is not None
        db.close()

        env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
        template = env.get_template("home.html")
        html = template.render(
            days=days,
            today_active=format_duration(today_totals["total_active"] or 0),
            week_active=format_duration(week_totals["total_active"] or 0),
            month_active=format_duration(month_totals["total_active"] or 0),
            total_days=len(tracked),
            is_running=is_running,
        )
        self._send_html(html)

    def _serve_alerts(self):
        db = Database()
        alerts = db.list_alerts()
        today_str = date.today().isoformat()

        for a in alerts:
            usage = db.query_today_usage_seconds(a["target_type"], a["target_name"], today_str)
            a["usage_minutes"] = int(usage / 60)
            a["usage_display"] = format_duration(usage)
            a["threshold_display"] = format_duration(a["threshold"] * 60)
            a["fired_today"] = a["last_fired"] == today_str
            a["pct"] = min(100, int(a["usage_minutes"] / a["threshold"] * 100)) if a["threshold"] else 0
        db.close()

        body = '''
<div class="card" style="border:2px dashed #cbd5e1;background:transparent;box-shadow:none;">
  <h3 style="color:#475569;font-size:0.95rem;margin-bottom:12px;">Add New Alert</h3>
  <form class="form-row" method="POST" action="/alerts/add">
    <select name="target_type"><option value="domain">Website</option><option value="app">App</option></select>
    <input type="text" name="target_name" placeholder="e.g. boardgamesarena.com or Slack" required>
    <input type="number" name="threshold" placeholder="min" min="1" value="30" required>
    <span class="meta">minutes</span>
    <button type="submit" class="btn btn-primary">Add Alert</button>
  </form>
</div>'''

        if not alerts:
            body += '<div class="empty"><p>No alerts yet. Add one above!</p></div>'
        else:
            for a in alerts:
                type_badge = f'<span class="badge badge-{a["target_type"]}">{a["target_type"]}</span>'
                if not a["enabled"]:
                    status_badge = '<span class="badge badge-disabled">disabled</span>'
                elif a["fired_today"]:
                    status_badge = '<span class="badge badge-fired">triggered today</span>'
                else:
                    status_badge = '<span class="badge badge-ok">active</span>'

                bar_class = "bar-safe" if a["pct"] < 75 else ("bar-warn" if a["pct"] < 100 else "bar-over")
                toggle_label = "Disable" if a["enabled"] else "Enable"
                toggle_val = "0" if a["enabled"] else "1"
                aid = a["id"]

                body += f'''<div class="card">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
    <span style="font-weight:600;font-size:1.1rem;">{a["target_name"]}</span>
    <span>{type_badge} {status_badge}</span>
  </div>
  <div class="bar-bg"><div class="bar-fill {bar_class}" style="width:{a['pct']}%"></div></div>
  <div class="meta">{a["usage_display"]} used / {a["threshold_display"]} limit ({a["pct"]}%)</div>
  <div class="actions">
    <form method="POST" action="/alerts/toggle" style="display:inline;">
      <input type="hidden" name="id" value="{aid}"><input type="hidden" name="enabled" value="{toggle_val}">
      <button type="submit" class="btn btn-toggle">{toggle_label}</button>
    </form>
    <form method="POST" action="/alerts/delete" style="display:inline;" onsubmit="return confirm('Delete?')">
      <input type="hidden" name="id" value="{aid}">
      <button type="submit" class="btn btn-delete">Delete</button>
    </form>
  </div>
</div>'''

        self._send_html(_page("Usage Alerts", body, "alerts"))

    def _serve_categories(self):
        db = Database()
        cats = db.list_categories()
        rules = db.get_category_rules()
        today_str = date.today().isoformat()
        cat_summary = db.query_category_summary(today_str, self.idle_threshold) if cats else []
        db.close()

        rules_by_cat = {}
        for r in rules:
            rules_by_cat.setdefault(r["category_name"], []).append(r)

        cat_time = {c["category"]: c["total_seconds"] for c in cat_summary}
        total_time = sum(cat_time.values()) or 1

        body = ''
        if not cats:
            body += '''<div class="card" style="text-align:center;">
                <p>No categories set up yet.</p>
                <form method="POST" action="/categories/init" style="margin-top:12px;">
                    <button type="submit" class="btn btn-primary">Initialize Default Categories</button>
                </form>
            </div>'''
        else:
            # Today's category breakdown chart
            body += '<div class="card"><h3 style="margin-bottom:16px;">Today\'s Category Breakdown</h3>'
            for c in cat_summary:
                pct = int(c["total_seconds"] / total_time * 100)
                body += f'''<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
                    <span style="min-width:120px;font-weight:500;">{c["category"]}</span>
                    <div class="bar-bg" style="flex:1;"><div class="bar-fill bar-blue" style="width:{pct}%"></div></div>
                    <span class="meta" style="min-width:80px;text-align:right;">{format_duration(c["total_seconds"])} ({pct}%)</span>
                </div>'''
            body += '</div>'

            # List categories
            for cat in cats:
                cat_rules = rules_by_cat.get(cat["name"], [])
                t = format_duration(cat_time.get(cat["name"], 0))
                body += f'<div class="card"><h3>{cat["name"]} <span class="meta">({t} today)</span></h3>'
                if cat_rules:
                    body += '<div style="margin:8px 0;display:flex;flex-wrap:wrap;gap:6px;">'
                    for r in cat_rules:
                        badge_cls = "badge-app" if r["rule_type"] == "app" else "badge-domain"
                        body += f'<span class="badge {badge_cls}">{r["rule_type"]}: {r["pattern"]}</span>'
                    body += '</div>'
                body += f'''<form class="form-row" method="POST" action="/categories/map" style="margin-top:8px;">
                    <input type="hidden" name="category_id" value="{cat["id"]}">
                    <select name="rule_type"><option value="app">App</option><option value="domain">Domain</option></select>
                    <input type="text" name="pattern" placeholder="App name or domain" required>
                    <button type="submit" class="btn btn-primary">Add</button>
                </form></div>'''

        # Add category form
        body += '''<div class="card" style="border:2px dashed #cbd5e1;background:transparent;box-shadow:none;">
            <h3 style="color:#475569;font-size:0.95rem;margin-bottom:12px;">Add New Category</h3>
            <form class="form-row" method="POST" action="/categories/add">
                <input type="text" name="name" placeholder="Category name" required>
                <button type="submit" class="btn btn-primary">Create</button>
            </form>
        </div>'''

        self._send_html(_page("Categories", body, "cat"))

    def _serve_goals(self):
        db = Database()
        goals = db.list_goals()
        today_str = date.today().isoformat()

        goal_progress = []
        for g in goals:
            progress = db.check_goal_progress(g, today_str, self.idle_threshold)
            goal_progress.append(progress)
        db.close()

        body = '''<div class="card" style="border:2px dashed #cbd5e1;background:transparent;box-shadow:none;">
            <h3 style="color:#475569;font-size:0.95rem;margin-bottom:12px;">Add New Goal</h3>
            <form class="form-row" method="POST" action="/goals/add">
                <select name="goal_type">
                    <option value="daily_total">Daily Total</option>
                    <option value="category">Category</option>
                    <option value="app">App</option>
                    <option value="domain">Domain</option>
                </select>
                <input type="text" name="target" placeholder="Target (leave empty for daily total)">
                <input type="number" name="minutes" placeholder="minutes" min="1" value="240" required>
                <span class="meta">minutes</span>
                <button type="submit" class="btn btn-primary">Add Goal</button>
            </form>
        </div>'''

        if not goal_progress:
            body += '<div class="empty"><p>No goals set. Add one above!</p></div>'
        else:
            for g in goal_progress:
                bar_class = "bar-safe" if g["pct"] < 50 else ("bar-warn" if g["pct"] < 100 else "bar-over")
                if g["pct"] >= 100:
                    bar_class = "bar-safe"  # Green when completed
                target_label = g["target"] or "Total Active Time"
                type_label = g["goal_type"].replace("_", " ").title()

                body += f'''<div class="card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div>
                            <span style="font-weight:600;font-size:1.1rem;">{target_label}</span>
                            <span class="badge badge-app">{type_label}</span>
                        </div>
                        <form method="POST" action="/goals/delete" style="display:inline;">
                            <input type="hidden" name="id" value="{g['id']}">
                            <button type="submit" class="btn btn-delete">Remove</button>
                        </form>
                    </div>
                    <div class="bar-bg" style="height:12px;margin:12px 0;">
                        <div class="bar-fill {bar_class}" style="width:{g['pct']}%;height:12px;"></div>
                    </div>
                    <div class="meta">
                        {format_duration(g['current_minutes'] * 60)} / {format_duration(g['target_minutes'] * 60)}
                        — {g['pct']}% {"Complete!" if g['pct'] >= 100 else ""}
                    </div>
                </div>'''

        self._send_html(_page("Daily Goals", body, "goals"))

    def _serve_projects(self):
        db = Database()
        projects = db.list_projects()
        rules = db.get_project_rules()
        today_str = date.today().isoformat()
        proj_summary = db.query_project_summary(today_str, self.idle_threshold)
        db.close()

        proj_time = {p["project"]: p for p in proj_summary}
        rules_by_proj = {}
        for r in rules:
            rules_by_proj.setdefault(r["project_name"], []).append(r)

        body = '''<div class="card" style="border:2px dashed #cbd5e1;background:transparent;box-shadow:none;">
            <h3 style="color:#475569;font-size:0.95rem;margin-bottom:12px;">Add New Project</h3>
            <form class="form-row" method="POST" action="/projects/add">
                <input type="text" name="name" placeholder="Project name" required>
                <input type="color" name="color" value="#3b82f6" style="width:40px;height:34px;border:none;">
                <button type="submit" class="btn btn-primary">Create Project</button>
            </form>
        </div>'''

        if not projects:
            body += '<div class="empty"><p>No projects yet. Create one above and map apps/domains to it.</p></div>'
        else:
            # Project time chart
            if proj_summary:
                total = sum(p["total_seconds"] for p in proj_summary) or 1
                body += '<div class="card"><h3 style="margin-bottom:16px;">Today\'s Project Time</h3>'
                for p in proj_summary:
                    pct = int(p["total_seconds"] / total * 100)
                    body += f'''<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
                        <span style="min-width:8px;height:8px;border-radius:50%;background:{p['color']};"></span>
                        <span style="min-width:120px;font-weight:500;">{p["project"]}</span>
                        <div class="bar-bg" style="flex:1;"><div class="bar-fill" style="width:{pct}%;background:{p['color']};"></div></div>
                        <span class="meta" style="min-width:80px;text-align:right;">{format_duration(p["total_seconds"])}</span>
                    </div>'''
                body += '</div>'

            for proj in projects:
                proj_rules = rules_by_proj.get(proj["name"], [])
                t_data = proj_time.get(proj["name"])
                t = format_duration(t_data["total_seconds"]) if t_data else "0s"
                body += f'''<div class="card">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div style="display:flex;align-items:center;gap:8px;">
                            <span style="width:12px;height:12px;border-radius:50%;background:{proj['color']};"></span>
                            <h3>{proj["name"]} <span class="meta">({t} today)</span></h3>
                        </div>
                        <form method="POST" action="/projects/delete" style="display:inline;">
                            <input type="hidden" name="id" value="{proj['id']}">
                            <button type="submit" class="btn btn-delete">Delete</button>
                        </form>
                    </div>'''
                if proj_rules:
                    body += '<div style="margin:8px 0;display:flex;flex-wrap:wrap;gap:6px;">'
                    for r in proj_rules:
                        badge_cls = "badge-app" if r["rule_type"] == "app" else "badge-domain"
                        body += f'<span class="badge {badge_cls}">{r["rule_type"]}: {r["pattern"]}</span>'
                    body += '</div>'
                body += f'''<form class="form-row" method="POST" action="/projects/map" style="margin-top:8px;">
                    <input type="hidden" name="project_id" value="{proj['id']}">
                    <select name="rule_type"><option value="app">App</option><option value="domain">Domain</option></select>
                    <input type="text" name="pattern" placeholder="App name or domain" required>
                    <button type="submit" class="btn btn-primary">Add</button>
                </form></div>'''

        self._send_html(_page("Projects", body, "proj"))

    def _serve_productivity(self, date_str=None):
        if not date_str:
            date_str = date.today().isoformat()
        db = Database()
        db.init_default_categories()
        from .productivity import calculate_productivity_score
        result = calculate_productivity_score(db, date_str, self.idle_threshold)
        db.close()

        score = result["score"]
        if score >= 80:
            color = "#22c55e"
        elif score >= 60:
            color = "#3b82f6"
        elif score >= 40:
            color = "#f59e0b"
        else:
            color = "#ef4444"

        body = f'''
        <div class="card" style="text-align:center;">
            <div class="score-circle" style="border:6px solid {color};color:{color};">
                {score}<span style="font-size:0.8rem;font-weight:400;">/100</span>
            </div>
            <div style="font-size:1.2rem;font-weight:600;margin-bottom:4px;">{result["rating"]}</div>
            <div class="meta">{date_str}</div>
        </div>
        <div class="summary-cards">
            <div class="stat-card"><div class="label">Productive</div><div class="value" style="color:#22c55e;">{result["productive_display"]}</div></div>
            <div class="stat-card"><div class="label">Distraction</div><div class="value" style="color:#ef4444;">{result["distraction_display"]}</div></div>
            <div class="stat-card"><div class="label">Neutral</div><div class="value" style="color:#64748b;">{result["neutral_display"]}</div></div>
        </div>'''

        # Category breakdown
        if result["categories"]:
            total = sum(c["total_seconds"] for c in result["categories"]) or 1
            body += '<div class="card"><h3 style="margin-bottom:16px;">Category Breakdown</h3>'
            for c in result["categories"]:
                pct = int(c["total_seconds"] / total * 100)
                body += f'''<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
                    <span style="min-width:120px;font-weight:500;">{c["category"]}</span>
                    <div class="bar-bg" style="flex:1;"><div class="bar-fill bar-blue" style="width:{pct}%"></div></div>
                    <span class="meta" style="min-width:80px;text-align:right;">{format_duration(c["total_seconds"])} ({pct}%)</span>
                </div>'''
            body += '</div>'

        self._send_html(_page("Productivity Score", body, "prod"))

    def _serve_insights(self, period="day"):
        db = Database()
        from .insights import generate_daily_insights, generate_weekly_insights, generate_monthly_insights
        if period == "week":
            items = generate_weekly_insights(db, idle_threshold=self.idle_threshold)
            title = "Weekly Insights"
        elif period == "month":
            items = generate_monthly_insights(db, idle_threshold=self.idle_threshold)
            title = "Monthly Insights"
        else:
            items = generate_daily_insights(db, idle_threshold=self.idle_threshold)
            title = "Today's Insights"
        db.close()

        body = f'''<div style="display:flex;gap:8px;margin-bottom:20px;justify-content:center;">
            <a href="/insights?period=day" class="btn {'btn-primary' if period == 'day' else 'btn-toggle'}">Today</a>
            <a href="/insights?period=week" class="btn {'btn-primary' if period == 'week' else 'btn-toggle'}">This Week</a>
            <a href="/insights?period=month" class="btn {'btn-primary' if period == 'month' else 'btn-toggle'}">This Month</a>
        </div>'''

        for item in items:
            body += f'<div class="insight-item">{item}</div>'

        self._send_html(_page(title, body, "ins"))

    def _serve_heatmap(self, date_str=None):
        db = Database()
        # Get last 7 days of hourly data for heatmap
        if date_str:
            end_date = date_str
            start_date = (date.fromisoformat(date_str) - timedelta(days=6)).isoformat()
        else:
            end_date = date.today().isoformat()
            start_date = (date.today() - timedelta(days=6)).isoformat()

        heatmap_data = db.query_range_hourly_heatmap(start_date, end_date, self.idle_threshold)
        db.close()

        # Build grid data
        grid = {}
        max_secs = 1
        for row in heatmap_data:
            key = (row["day"], row["hour"])
            grid[key] = row["active_seconds"]
            max_secs = max(max_secs, row["active_seconds"])

        # Generate 7 days
        days = []
        d = date.fromisoformat(start_date)
        while d.isoformat() <= end_date:
            days.append(d)
            d += timedelta(days=1)

        body = '<div class="card">'
        # Hour headers
        body += '<div class="heatmap-grid">'
        body += '<div></div>'  # Empty corner
        for h in range(24):
            body += f'<div class="hour-label">{h}</div>'

        for d in days:
            day_label = d.strftime("%a %d")
            body += f'<div class="heatmap-label">{day_label}</div>'
            for h in range(24):
                secs = grid.get((d.isoformat(), h), 0)
                intensity = secs / max_secs if max_secs else 0
                if intensity == 0:
                    bg = "#f1f5f9"
                    text_color = "transparent"
                elif intensity < 0.25:
                    bg = "#bfdbfe"
                    text_color = "#1e40af"
                elif intensity < 0.5:
                    bg = "#60a5fa"
                    text_color = "#fff"
                elif intensity < 0.75:
                    bg = "#3b82f6"
                    text_color = "#fff"
                else:
                    bg = "#1d4ed8"
                    text_color = "#fff"
                t = format_duration(secs) if secs > 0 else ""
                body += f'<div class="heatmap-cell" style="background:{bg};color:{text_color};" title="{d.isoformat()} {h}:00 — {t}">{t if secs >= 60 else ""}</div>'

        body += '</div>'

        # Legend
        body += '''<div style="display:flex;align-items:center;gap:8px;margin-top:12px;justify-content:center;">
            <span class="meta">Less</span>
            <div style="width:16px;height:16px;background:#f1f5f9;border-radius:3px;"></div>
            <div style="width:16px;height:16px;background:#bfdbfe;border-radius:3px;"></div>
            <div style="width:16px;height:16px;background:#60a5fa;border-radius:3px;"></div>
            <div style="width:16px;height:16px;background:#3b82f6;border-radius:3px;"></div>
            <div style="width:16px;height:16px;background:#1d4ed8;border-radius:3px;"></div>
            <span class="meta">More</span>
        </div>'''
        body += '</div>'

        self._send_html(_page("Activity Heatmap", body, "heat"))

    def _serve_compare(self, period="week", qs=None):
        qs = qs or {}
        db = Database()
        today = date.today()

        # Check for custom date params
        custom_c_start = qs.get("c_start", [None])[0]
        custom_p_start = qs.get("p_start", [None])[0]

        if period == "month":
            if custom_c_start and custom_p_start:
                # Handle "YYYY-MM" from month input or "YYYY-MM-DD"
                if len(custom_c_start) == 7:
                    custom_c_start += "-01"
                if len(custom_p_start) == 7:
                    custom_p_start += "-01"
                c_ref = date.fromisoformat(custom_c_start)
                p_ref = date.fromisoformat(custom_p_start)
                c_start, c_end = get_month_range(c_ref)
                p_start, p_end = get_month_range(p_ref)
                c_month_label = c_ref.strftime("%B %Y")
                p_month_label = p_ref.strftime("%B %Y")
                label_c, label_p = c_month_label, p_month_label
            else:
                c_start, c_end = get_month_range(today)
                prev_month = today.replace(day=1) - timedelta(days=1)
                p_start, p_end = get_month_range(prev_month)
                label_c, label_p = "This Month", "Last Month"
        else:
            if custom_c_start and custom_p_start:
                c_ref = date.fromisoformat(custom_c_start)
                p_ref = date.fromisoformat(custom_p_start)
                c_start, c_end = get_week_range(c_ref)
                p_start, p_end = get_week_range(p_ref)
                label_c = f"Week of {c_start}"
                label_p = f"Week of {p_start}"
            else:
                c_start, c_end = get_week_range(today)
                p_start, p_end = get_week_range(today - timedelta(weeks=1))
                label_c, label_p = "This Week", "Last Week"

        data = db.query_comparison(c_start, c_end, p_start, p_end, self.idle_threshold)
        db.close()

        c_active = data["current"]["totals"]["total_active"] or 0
        p_active = data["previous"]["totals"]["total_active"] or 0

        body = f'''<div style="display:flex;gap:8px;margin-bottom:20px;justify-content:center;">
            <a href="/compare?period=week" class="btn {'btn-primary' if period == 'week' else 'btn-toggle'}">Week vs Week</a>
            <a href="/compare?period=month" class="btn {'btn-primary' if period == 'month' else 'btn-toggle'}">Month vs Month</a>
        </div>'''

        # Custom date picker
        if period == "month":
            body += f'''<div class="card" style="border:2px dashed #cbd5e1;background:transparent;box-shadow:none;">
                <h3 style="color:#475569;font-size:0.9rem;margin-bottom:10px;">Custom Month Comparison</h3>
                <form class="form-row" method="GET" action="/compare">
                    <input type="hidden" name="period" value="month">
                    <label class="meta">Period A:</label>
                    <input type="month" name="p_start" value="{p_start[:7]}" style="padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:0.85rem;">
                    <label class="meta">Period B:</label>
                    <input type="month" name="c_start" value="{c_start[:7]}" style="padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:0.85rem;">
                    <button type="submit" class="btn btn-primary">Compare</button>
                </form>
            </div>'''
        else:
            body += f'''<div class="card" style="border:2px dashed #cbd5e1;background:transparent;box-shadow:none;">
                <h3 style="color:#475569;font-size:0.9rem;margin-bottom:10px;">Custom Week Comparison</h3>
                <p class="meta" style="margin-bottom:8px;">Pick any date within each week you want to compare.</p>
                <form class="form-row" method="GET" action="/compare">
                    <input type="hidden" name="period" value="week">
                    <label class="meta">Week A (any date in week):</label>
                    <input type="date" name="p_start" value="{p_start}" style="padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:0.85rem;">
                    <label class="meta">Week B (any date in week):</label>
                    <input type="date" name="c_start" value="{c_start}" style="padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:0.85rem;">
                    <button type="submit" class="btn btn-primary">Compare</button>
                </form>
            </div>'''

        # Total comparison
        change_pct = ((c_active - p_active) / p_active * 100) if p_active else 0
        change_color = "#22c55e" if change_pct >= 0 else "#ef4444"
        change_sign = "+" if change_pct >= 0 else ""

        body += f'''<div class="summary-cards">
            <div class="stat-card"><div class="label">{label_p}</div><div class="value">{format_duration(p_active)}</div><div class="meta">{p_start} to {p_end}</div></div>
            <div class="stat-card highlight"><div class="label">{label_c}</div><div class="value">{format_duration(c_active)}</div><div class="meta">{c_start} to {c_end}</div></div>
            <div class="stat-card"><div class="label">Change</div><div class="value" style="color:{change_color};">{change_sign}{change_pct:.0f}%</div></div>
        </div>'''

        # App comparison table
        c_apps = {a["app_name"]: a["total_seconds"] for a in data["current"]["apps"]}
        p_apps = {a["app_name"]: a["total_seconds"] for a in data["previous"]["apps"]}
        all_apps = sorted(set(list(c_apps.keys())[:8] + list(p_apps.keys())[:8]),
                          key=lambda a: c_apps.get(a, 0), reverse=True)[:10]

        body += '<div class="card"><h3 style="margin-bottom:16px;">App Comparison</h3><table>'
        body += f'<tr><th>App</th><th style="text-align:right;">{label_p}</th><th style="text-align:right;">{label_c}</th><th style="text-align:right;">Change</th></tr>'
        for app in all_apps:
            c_secs = c_apps.get(app, 0)
            p_secs = p_apps.get(app, 0)
            if p_secs > 0:
                ch = ((c_secs - p_secs) / p_secs * 100)
                ch_str = f'<span style="color:{"#22c55e" if ch >= 0 else "#ef4444"}">{"+" if ch >= 0 else ""}{ch:.0f}%</span>'
            else:
                ch_str = '<span class="meta">new</span>'
            body += f'<tr><td>{app}</td><td style="text-align:right;">{format_duration(p_secs)}</td><td style="text-align:right;">{format_duration(c_secs)}</td><td style="text-align:right;">{ch_str}</td></tr>'
        body += '</table></div>'

        self._send_html(_page(f"Compare: {label_p} vs {label_c}", body, "comp"))

    def _serve_pomodoro(self):
        db = Database()
        active = db.get_active_pomodoro()
        today_pomos = db.get_today_pomodoros()
        db.close()

        completed = sum(1 for p in today_pomos if p["completed"] and p["session_type"] == "work")

        body = '''<p class="meta" style="text-align:center;margin-bottom:20px;">
            A time management method: work in focused sprints (usually 25 min), then take a short break (5 min). Repeat.
        </p>'''

        body += f'''<div class="summary-cards">
            <div class="stat-card highlight"><div class="label">Completed Today</div><div class="value">{completed}</div></div>
            <div class="stat-card"><div class="label">Total Sessions</div><div class="value">{len(today_pomos)}</div></div>
        </div>'''

        if active:
            start = datetime.fromisoformat(active["start_time"])
            elapsed = (datetime.now() - start).total_seconds()
            total = active["duration_minutes"] * 60
            remaining = max(0, total - elapsed)
            pct = min(100, int(elapsed / total * 100))

            body += f'''<div class="card" style="text-align:center;">
                <h3>{active["session_type"].title()} Session</h3>
                <div style="font-size:3rem;font-weight:700;color:#2563eb;margin:20px 0;">{format_duration(remaining)}</div>
                <div class="bar-bg" style="height:12px;margin:16px 0;">
                    <div class="bar-fill bar-blue" style="width:{pct}%;height:12px;"></div>
                </div>
                <div class="meta">Started at {start.strftime("%H:%M")} — {active["duration_minutes"]}m session</div>
                <form method="POST" action="/pomodoro/stop" style="margin-top:16px;">
                    <button type="submit" class="btn btn-delete">Cancel</button>
                </form>
            </div>
            <meta http-equiv="refresh" content="10">'''
        else:
            body += '''<div class="card" style="text-align:center;">
                <h3 style="margin-bottom:16px;">Start a Pomodoro</h3>
                <form method="POST" action="/pomodoro/start">
                    <div class="form-row" style="justify-content:center;">
                        <label>Work:</label>
                        <input type="number" name="work" value="25" min="1" style="width:70px;text-align:center;"> min
                        <label style="margin-left:12px;">Break:</label>
                        <input type="number" name="break" value="5" min="1" style="width:70px;text-align:center;"> min
                    </div>
                    <button type="submit" class="btn btn-primary" style="margin-top:16px;padding:10px 32px;font-size:1rem;">Start</button>
                </form>
            </div>'''

        # History
        if today_pomos:
            body += '<div class="card"><h3 style="margin-bottom:12px;">Today\'s Sessions</h3><table>'
            body += '<tr><th>Time</th><th>Type</th><th>Duration</th><th>Status</th></tr>'
            for p in reversed(today_pomos):
                start = datetime.fromisoformat(p["start_time"]).strftime("%H:%M")
                status = '<span class="badge badge-ok">completed</span>' if p["completed"] else '<span class="badge badge-disabled">cancelled</span>'
                body += f'<tr><td>{start}</td><td>{p["session_type"]}</td><td>{p["duration_minutes"]}m</td><td>{status}</td></tr>'
            body += '</table></div>'

        self._send_html(_page("Pomodoro Timer", body, "pomo"))

    def _serve_focus(self):
        db = Database()
        active = db.get_active_focus_session()
        db.close()

        body = ''
        if active:
            start = datetime.fromisoformat(active["start_time"])
            elapsed = (datetime.now() - start).total_seconds()
            total = active["duration_minutes"] * 60
            remaining = max(0, total - elapsed)
            pct = min(100, int(elapsed / total * 100))

            body += f'''<div class="card" style="text-align:center;">
                <h3 style="color:#dc2626;">Focus Mode Active</h3>
                <div style="font-size:3rem;font-weight:700;color:#dc2626;margin:20px 0;">{format_duration(remaining)}</div>
                <div class="bar-bg" style="height:12px;margin:16px 0;">
                    <div class="bar-fill bar-over" style="width:{pct}%;height:12px;"></div>
                </div>'''
            if active["blocked_apps"]:
                body += f'<div class="meta">Blocked apps: {", ".join(active["blocked_apps"])}</div>'
            if active["blocked_domains"]:
                body += f'<div class="meta">Blocked domains: {", ".join(active["blocked_domains"])}</div>'
            body += f'''<form method="POST" action="/focus/stop" style="margin-top:16px;">
                    <button type="submit" class="btn btn-delete">End Focus</button>
                </form>
            </div>
            <meta http-equiv="refresh" content="10">'''
        else:
            body += '''<div class="card">
                <h3 style="margin-bottom:16px;text-align:center;">Start Focus Session</h3>
                <form method="POST" action="/focus/start">
                    <div class="form-row" style="justify-content:center;">
                        <label>Duration:</label>
                        <input type="number" name="minutes" value="25" min="1" style="width:70px;text-align:center;"> minutes
                    </div>
                    <div class="form-row">
                        <label>Block apps:</label>
                        <input type="text" name="blocked_apps" placeholder="Slack, Discord (comma-separated)">
                    </div>
                    <div class="form-row">
                        <label>Block sites:</label>
                        <input type="text" name="blocked_domains" placeholder="twitter.com, reddit.com (comma-separated)">
                    </div>
                    <div style="text-align:center;margin-top:12px;">
                        <button type="submit" class="btn btn-primary" style="padding:10px 32px;font-size:1rem;">Start Focus</button>
                    </div>
                </form>
            </div>'''

        self._send_html(_page("Focus Mode", body, "focus"))

    def _serve_streaks(self):
        db = Database()
        all_streaks = db.list_streaks()

        # Auto-calculate tracking streak
        tracked_dates = db.query_all_tracked_dates(self.idle_threshold)
        db.close()

        # Calculate tracking streak
        tracking_streak = 0
        if tracked_dates:
            today = date.today()
            d = today
            date_set = {row["day"] for row in tracked_dates}
            while d.isoformat() in date_set:
                tracking_streak += 1
                d -= timedelta(days=1)

        body = f'''<div class="summary-cards">
            <div class="stat-card highlight">
                <div class="label">Tracking Streak</div>
                <div class="value">{tracking_streak} days</div>
            </div>
            <div class="stat-card">
                <div class="label">Total Days Tracked</div>
                <div class="value">{len(tracked_dates)}</div>
            </div>
        </div>'''

        if all_streaks:
            body += '<div class="card"><h3 style="margin-bottom:12px;">Goal Streaks</h3><table>'
            body += '<tr><th>Type</th><th>Target</th><th>Current</th><th>Best</th><th>Last Active</th></tr>'
            for s in all_streaks:
                target = s["target"] or "all"
                body += f'<tr><td>{s["streak_type"]}</td><td>{target}</td><td style="font-weight:600;">{s["current"]} days</td><td>{s["best"]} days</td><td>{s["last_date"] or "-"}</td></tr>'
            body += '</table></div>'

        # Streak visualization
        if tracked_dates:
            body += '<div class="card"><h3 style="margin-bottom:12px;">Activity Calendar (Last 30 days)</h3>'
            body += '<div style="display:flex;flex-wrap:wrap;gap:4px;">'
            date_set = {row["day"]: row["total_active"] for row in tracked_dates}
            max_active = max(date_set.values()) if date_set else 1
            for i in range(29, -1, -1):
                d = (date.today() - timedelta(days=i)).isoformat()
                active = date_set.get(d, 0)
                intensity = active / max_active if max_active else 0
                if intensity == 0:
                    bg = "#f1f5f9"
                elif intensity < 0.25:
                    bg = "#bfdbfe"
                elif intensity < 0.5:
                    bg = "#60a5fa"
                elif intensity < 0.75:
                    bg = "#3b82f6"
                else:
                    bg = "#1d4ed8"
                body += f'<div style="width:24px;height:24px;background:{bg};border-radius:4px;" title="{d}: {format_duration(active)}"></div>'
            body += '</div></div>'

        self._send_html(_page("Streaks", body, "streak"))

    def _serve_export(self):
        today_str = date.today().isoformat()
        body = f'''<div class="card">
            <h3 style="margin-bottom:16px;">Export Your Data</h3>
            <div style="display:flex;flex-direction:column;gap:12px;">
                <a href="/api/export?type=day&date={today_str}" class="btn btn-primary" style="text-align:center;padding:12px;">
                    Download Today's Report (CSV)
                </a>
                <a href="/api/export?type=week" class="btn btn-toggle" style="text-align:center;padding:12px;">
                    Download Weekly Report (CSV)
                </a>
                <a href="/api/export?type=month" class="btn btn-toggle" style="text-align:center;padding:12px;">
                    Download Monthly Report (CSV)
                </a>
                <a href="/api/export?type=raw&date={today_str}" class="btn btn-edit" style="text-align:center;padding:12px;">
                    Download Raw Data (CSV)
                </a>
            </div>
        </div>
        <div class="card">
            <h3 style="margin-bottom:8px;">Data Location</h3>
            <p class="meta">All data is stored locally at <code>~/.timecalc/timecalc.db</code></p>
            <p class="meta" style="margin-top:4px;">Exports are saved to <code>~/.timecalc/exports/</code></p>
        </div>'''
        self._send_html(_page("Export Data", body, "exp"))

    def _serve_calendar(self, date_str=None):
        db = Database()
        from .calendar_integration import get_calendar_with_usage
        data = get_calendar_with_usage(db, date_str, self.idle_threshold)
        db.close()

        body = f'''<div class="stat-card highlight" style="text-align:center;margin-bottom:20px;">
            <div class="label">Total Active</div><div class="value">{data["total_active"]}</div>
        </div>'''

        if data["events"]:
            body += '<div class="card"><h3 style="margin-bottom:12px;">Calendar Events</h3>'
            for e in data["events"]:
                body += f'<div style="padding:8px 0;border-bottom:1px solid #f1f5f9;">{e["start"]} — {e["end"]}: <strong>{e["title"]}</strong></div>'
            body += '</div>'

        # Hourly activity
        max_secs = max((h["active_seconds"] for h in data["hourly_activity"]), default=1) or 1
        body += '<div class="card"><h3 style="margin-bottom:12px;">Hourly Activity</h3>'
        for h in data["hourly_activity"]:
            if h["active_seconds"] > 0:
                pct = int(h["active_seconds"] / max_secs * 100)
                body += f'''<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
                    <span style="min-width:40px;text-align:right;color:#64748b;font-size:0.85rem;">{h["hour"]:02d}:00</span>
                    <div class="bar-bg" style="flex:1;"><div class="bar-fill bar-blue" style="width:{pct}%"></div></div>
                    <span class="meta" style="min-width:50px;">{format_duration(h["active_seconds"])}</span>
                </div>'''
        body += '</div>'

        self._send_html(_page(f"Calendar — {data['date']}", body, ""))

    def _serve_team(self):
        db = Database()
        from .team import generate_team_snapshot
        snapshot = generate_team_snapshot(db, self.idle_threshold)
        db.close()

        body = f'''<div class="card">
            <h3>Your Shareable Snapshot</h3>
            <pre style="background:#f8fafc;padding:16px;border-radius:8px;overflow-x:auto;font-size:0.8rem;margin-top:12px;">{json.dumps(snapshot, indent=2)}</pre>
            <p class="meta" style="margin-top:8px;">Anonymous ID: {snapshot["member_id"]} — no personal data is shared.</p>
        </div>'''
        self._send_html(_page("Team Dashboard", body, ""))

    def _serve_email(self, msg=None):
        from .email_report import load_smtp_config
        config = load_smtp_config()
        has_config = config is not None

        body = ''
        if msg:
            is_error = "fail" in msg.lower() or "error" in msg.lower() or "no email" in msg.lower()
            color = "#ef4444" if is_error else "#22c55e"
            body += f'<div class="card" style="border-left:4px solid {color};"><p style="color:{color};font-weight:500;">{msg}</p></div>'

        # Send report form
        body += '''<div class="card">
            <h3 style="margin-bottom:16px;">Send Report via Email</h3>'''

        if not has_config:
            body += '<p class="meta" style="margin-bottom:12px;color:#f59e0b;">Set up your email settings below before sending.</p>'

        body += f'''<form method="POST" action="/email/send">
                <div class="form-row">
                    <label class="meta" style="min-width:80px;">To:</label>
                    <input type="email" name="to_email" placeholder="recipient@example.com" required style="flex:1;">
                </div>
                <div class="form-row">
                    <label class="meta" style="min-width:80px;">Report:</label>
                    <select name="period" style="padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:0.85rem;">
                        <option value="day">Today's Report</option>
                        <option value="week">Weekly Report</option>
                        <option value="month">Monthly Report</option>
                    </select>
                </div>
                <div class="form-row">
                    <label class="meta" style="min-width:80px;">Attach CSV:</label>
                    <label style="display:flex;align-items:center;gap:6px;font-size:0.85rem;">
                        <input type="checkbox" name="attach_csv" value="1" checked> Include CSV data file
                    </label>
                </div>
                <div style="margin-top:12px;">
                    <button type="submit" class="btn btn-primary" style="padding:10px 24px;" {"disabled" if not has_config else ""}>
                        Send Email
                    </button>
                </div>
            </form>
        </div>'''

        # SMTP setup
        body += '<div class="card">'
        if has_config:
            body += f'''<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
                <h3>Email Settings</h3>
                <span class="badge badge-ok">Configured</span>
            </div>
            <div class="meta" style="margin-bottom:12px;">
                <p>SMTP Host: <strong>{config.get("smtp_host", "")}</strong>:{config.get("smtp_port", "587")}</p>
                <p>From: <strong>{config.get("from_email", config.get("smtp_user", ""))}</strong></p>
            </div>
            <details style="margin-top:12px;">
                <summary style="cursor:pointer;color:#2563eb;font-size:0.85rem;">Update settings</summary>'''
        else:
            body += '''<h3 style="margin-bottom:16px;">Email Settings</h3>
            <p class="meta" style="margin-bottom:12px;">
                Configure your SMTP settings to send reports. Works with Gmail, Outlook, or any SMTP server.
            </p>'''

        smtp_host = config.get("smtp_host", "") if config else ""
        smtp_port = config.get("smtp_port", "587") if config else "587"
        smtp_user = config.get("smtp_user", "") if config else ""
        from_email = config.get("from_email", "") if config else ""

        body += f'''<form method="POST" action="/email/setup" style="margin-top:12px;">
                <div class="form-row">
                    <label class="meta" style="min-width:100px;">SMTP Host:</label>
                    <input type="text" name="smtp_host" placeholder="smtp.gmail.com" value="{smtp_host}" required>
                </div>
                <div class="form-row">
                    <label class="meta" style="min-width:100px;">SMTP Port:</label>
                    <input type="number" name="smtp_port" value="{smtp_port}" style="width:100px;">
                </div>
                <div class="form-row">
                    <label class="meta" style="min-width:100px;">Username:</label>
                    <input type="text" name="smtp_user" placeholder="your@gmail.com" value="{smtp_user}">
                </div>
                <div class="form-row">
                    <label class="meta" style="min-width:100px;">Password:</label>
                    <input type="password" name="smtp_password" placeholder="App password (not your regular password)">
                </div>
                <div class="form-row">
                    <label class="meta" style="min-width:100px;">From Email:</label>
                    <input type="email" name="from_email" placeholder="your@gmail.com" value="{from_email}">
                </div>
                <div style="display:flex;gap:8px;margin-top:12px;">
                    <button type="submit" class="btn btn-primary">Save Settings</button>'''

        if has_config:
            body += '''</div></form>
            <form method="POST" action="/email/delete-config" style="margin-top:8px;" onsubmit="return confirm('Remove email settings?')">
                <button type="submit" class="btn btn-delete">Remove Settings</button>
            </form>
            </details>'''
        else:
            body += '</div></form>'

        body += '</div>'

        # Help section
        body += '''<div class="card">
            <h3 style="margin-bottom:8px;">Setup Guide</h3>
            <div class="meta" style="line-height:1.8;">
                <p><strong>Gmail:</strong> Host: smtp.gmail.com, Port: 587. Use an
                <a href="https://support.google.com/accounts/answer/185833" style="color:#2563eb;">App Password</a>
                (not your regular password). Enable 2FA first.</p>
                <p style="margin-top:8px;"><strong>Outlook:</strong> Host: smtp.office365.com, Port: 587.</p>
                <p style="margin-top:8px;"><strong>Other:</strong> Use your email provider's SMTP settings.</p>
            </div>
        </div>'''

        self._send_html(_page("Email Reports", body, "email"))

    def _serve_report(self, period: str, date_str: str | None = None):
        db = Database()
        reporter = Reporter(db, idle_threshold=self.idle_threshold)

        if period == "week":
            ref = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else None
            report = reporter.generate_weekly_report(ref)
        elif period == "month":
            ref = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else None
            report = reporter.generate_monthly_report(ref)
        else:
            if not date_str:
                date_str = date.today().isoformat()
            report = reporter.generate_daily_report(date_str)

        db.close()

        if report.total_tracked_seconds == 0:
            html = self._empty_report_page(period, date_str or "today")
        else:
            html = render_report_html(report)

        # Inject navigation bar + auto-refresh
        nav = _nav("week" if period == "week" else "month" if period == "month" else "")
        html = html.replace("<body>", f"<body style='padding-top:60px;'>{nav}", 1)
        html = html.replace("<head>", f"<head>\n<style>{BASE_CSS}</style>\n<meta http-equiv='refresh' content='30'>", 1)

        self._send_html(html)

    def _empty_report_page(self, period, label):
        body = f'''<div style="text-align:center;padding:60px 20px;">
            <h2>No data for {label}</h2>
            <p class="meta">No tracking data recorded for this {period}.</p>
            <a href="/" style="color:#2563eb;">Back to Dashboard</a>
        </div>'''
        return _page(f"No Data — {label}", body)

    def _send_html(self, html):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def _send(self, code, message):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(message.encode())

    def log_message(self, format, *args):
        pass


def run_live_server(port: int = 7777, idle_threshold: int = 300):
    """Start the live dashboard server."""
    DashboardHandler.idle_threshold = idle_threshold
    server = HTTPServer(("127.0.0.1", port), DashboardHandler)
    server.serve_forever()
