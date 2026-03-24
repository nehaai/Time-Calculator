"""SQLite database layer for SoThatsWhereMyTimeWent."""

import sqlite3
from datetime import datetime
from pathlib import Path

from .config import DB_PATH, POLL_INTERVAL_SECONDS, ensure_dirs
from .models import ActivitySample, AppSummary, DailyReport

SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp    TEXT NOT NULL,
    app_name     TEXT NOT NULL,
    is_browser   INTEGER NOT NULL DEFAULT 0,
    tab_url      TEXT,
    tab_title    TEXT,
    tab_domain   TEXT,
    is_idle      INTEGER NOT NULL DEFAULT 0,
    idle_seconds REAL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_activity_timestamp ON activity(timestamp);
CREATE INDEX IF NOT EXISTS idx_activity_app ON activity(app_name);
CREATE INDEX IF NOT EXISTS idx_activity_domain ON activity(tab_domain);
CREATE INDEX IF NOT EXISTS idx_activity_date ON activity(date(timestamp));

CREATE TABLE IF NOT EXISTS sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time TEXT NOT NULL,
    end_time   TEXT,
    pid        INTEGER
);

CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL,
    target_name TEXT NOT NULL,
    threshold   INTEGER NOT NULL,
    enabled     INTEGER NOT NULL DEFAULT 1,
    last_fired  TEXT
);

CREATE TABLE IF NOT EXISTS categories (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS category_rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    rule_type   TEXT NOT NULL,  -- 'app' or 'domain'
    pattern     TEXT NOT NULL,
    UNIQUE(rule_type, pattern)
);

CREATE TABLE IF NOT EXISTS goals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_type  TEXT NOT NULL,  -- 'daily_total', 'category', 'app', 'domain'
    target     TEXT,           -- category name, app name, or domain (NULL for daily_total)
    minutes    INTEGER NOT NULL,
    enabled    INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    color       TEXT DEFAULT '#3b82f6'
);

CREATE TABLE IF NOT EXISTS project_rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    rule_type   TEXT NOT NULL,  -- 'app' or 'domain'
    pattern     TEXT NOT NULL,
    UNIQUE(rule_type, pattern)
);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time  TEXT NOT NULL,
    end_time    TEXT,
    duration_minutes INTEGER NOT NULL,
    blocked_apps TEXT,    -- JSON list
    blocked_domains TEXT  -- JSON list
);

CREATE TABLE IF NOT EXISTS pomodoro_sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time  TEXT NOT NULL,
    end_time    TEXT,
    duration_minutes INTEGER NOT NULL DEFAULT 25,
    break_minutes    INTEGER NOT NULL DEFAULT 5,
    session_type     TEXT NOT NULL DEFAULT 'work',  -- 'work' or 'break'
    completed        INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS streaks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    streak_type TEXT NOT NULL,  -- 'daily_goal', 'tracking'
    target      TEXT,           -- goal target (NULL for tracking streak)
    current     INTEGER NOT NULL DEFAULT 0,
    best        INTEGER NOT NULL DEFAULT 0,
    last_date   TEXT            -- last date the streak was maintained
);
"""


class Database:
    def __init__(self, db_path: Path | None = None):
        ensure_dirs()
        self.db_path = db_path or DB_PATH
        self.conn = sqlite3.connect(str(self.db_path), timeout=10)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def insert_sample(self, sample: ActivitySample):
        self.conn.execute(
            """INSERT INTO activity
               (timestamp, app_name, is_browser, tab_url, tab_title, tab_domain, is_idle, idle_seconds)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                sample.timestamp.isoformat(),
                sample.app_name,
                int(sample.is_browser),
                sample.tab_url,
                sample.tab_title,
                sample.tab_domain,
                int(sample.is_idle),
                sample.idle_seconds,
            ),
        )
        self.conn.commit()

    def start_session(self, pid: int) -> int:
        cursor = self.conn.execute(
            "INSERT INTO sessions (start_time, pid) VALUES (?, ?)",
            (datetime.now().isoformat(), pid),
        )
        self.conn.commit()
        return cursor.lastrowid

    def end_session(self, session_id: int):
        self.conn.execute(
            "UPDATE sessions SET end_time = ? WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )
        self.conn.commit()

    def get_active_session(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM sessions WHERE end_time IS NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def query_app_summary(self, date_str: str, idle_threshold: float = 300) -> list[dict]:
        rows = self.conn.execute(
            """SELECT app_name, is_browser,
                      COUNT(*) * ? as total_seconds
               FROM activity
               WHERE date(timestamp) = ?
                 AND idle_seconds < ?
               GROUP BY app_name
               ORDER BY total_seconds DESC""",
            (POLL_INTERVAL_SECONDS, date_str, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_domain_summary(self, date_str: str, idle_threshold: float = 300) -> list[dict]:
        rows = self.conn.execute(
            """SELECT tab_domain,
                      COUNT(*) * ? as total_seconds
               FROM activity
               WHERE date(timestamp) = ?
                 AND is_browser = 1
                 AND tab_domain IS NOT NULL
                 AND idle_seconds < ?
               GROUP BY tab_domain
               ORDER BY total_seconds DESC""",
            (POLL_INTERVAL_SECONDS, date_str, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_domain_summary_for_app(self, date_str: str, app_name: str, idle_threshold: float = 300) -> list[dict]:
        rows = self.conn.execute(
            """SELECT tab_domain,
                      COUNT(*) * ? as total_seconds
               FROM activity
               WHERE date(timestamp) = ?
                 AND app_name = ?
                 AND is_browser = 1
                 AND tab_domain IS NOT NULL
                 AND idle_seconds < ?
               GROUP BY tab_domain
               ORDER BY total_seconds DESC""",
            (POLL_INTERVAL_SECONDS, date_str, app_name, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_day_totals(self, date_str: str, idle_threshold: float = 300) -> dict:
        row = self.conn.execute(
            """SELECT
                 COUNT(*) * ? as total_tracked,
                 SUM(CASE WHEN idle_seconds < ? THEN 1 ELSE 0 END) * ? as total_active,
                 SUM(CASE WHEN idle_seconds >= ? THEN 1 ELSE 0 END) * ? as total_idle
               FROM activity
               WHERE date(timestamp) = ?""",
            (
                POLL_INTERVAL_SECONDS,
                idle_threshold, POLL_INTERVAL_SECONDS,
                idle_threshold, POLL_INTERVAL_SECONDS,
                date_str,
            ),
        ).fetchone()
        if row and row["total_tracked"]:
            return dict(row)
        return {"total_tracked": 0, "total_active": 0, "total_idle": 0}

    # ── Range-based queries (for weekly / monthly reports) ──

    def query_range_totals(self, start_date: str, end_date: str, idle_threshold: float = 300) -> dict:
        row = self.conn.execute(
            """SELECT
                 COUNT(*) * ? as total_tracked,
                 SUM(CASE WHEN idle_seconds < ? THEN 1 ELSE 0 END) * ? as total_active,
                 SUM(CASE WHEN idle_seconds >= ? THEN 1 ELSE 0 END) * ? as total_idle
               FROM activity
               WHERE date(timestamp) BETWEEN ? AND ?""",
            (
                POLL_INTERVAL_SECONDS,
                idle_threshold, POLL_INTERVAL_SECONDS,
                idle_threshold, POLL_INTERVAL_SECONDS,
                start_date, end_date,
            ),
        ).fetchone()
        if row and row["total_tracked"]:
            return dict(row)
        return {"total_tracked": 0, "total_active": 0, "total_idle": 0}

    def query_range_app_summary(self, start_date: str, end_date: str, idle_threshold: float = 300) -> list[dict]:
        rows = self.conn.execute(
            """SELECT app_name, is_browser,
                      COUNT(*) * ? as total_seconds
               FROM activity
               WHERE date(timestamp) BETWEEN ? AND ?
                 AND idle_seconds < ?
               GROUP BY app_name
               ORDER BY total_seconds DESC""",
            (POLL_INTERVAL_SECONDS, start_date, end_date, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_range_domain_summary(self, start_date: str, end_date: str, idle_threshold: float = 300) -> list[dict]:
        rows = self.conn.execute(
            """SELECT tab_domain,
                      COUNT(*) * ? as total_seconds
               FROM activity
               WHERE date(timestamp) BETWEEN ? AND ?
                 AND is_browser = 1
                 AND tab_domain IS NOT NULL
                 AND idle_seconds < ?
               GROUP BY tab_domain
               ORDER BY total_seconds DESC""",
            (POLL_INTERVAL_SECONDS, start_date, end_date, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_range_domain_for_app(self, start_date: str, end_date: str, app_name: str, idle_threshold: float = 300) -> list[dict]:
        rows = self.conn.execute(
            """SELECT tab_domain,
                      COUNT(*) * ? as total_seconds
               FROM activity
               WHERE date(timestamp) BETWEEN ? AND ?
                 AND app_name = ?
                 AND is_browser = 1
                 AND tab_domain IS NOT NULL
                 AND idle_seconds < ?
               GROUP BY tab_domain
               ORDER BY total_seconds DESC""",
            (POLL_INTERVAL_SECONDS, start_date, end_date, app_name, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_range_daily_breakdown(self, start_date: str, end_date: str, idle_threshold: float = 300) -> list[dict]:
        """Get per-day active time within a date range (for trend charts)."""
        rows = self.conn.execute(
            """SELECT date(timestamp) as day,
                      SUM(CASE WHEN idle_seconds < ? THEN 1 ELSE 0 END) * ? as active_seconds
               FROM activity
               WHERE date(timestamp) BETWEEN ? AND ?
               GROUP BY day
               ORDER BY day""",
            (idle_threshold, POLL_INTERVAL_SECONDS, start_date, end_date),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_all_tracked_dates(self, idle_threshold: float = 300) -> list[dict]:
        """Get all dates with tracking data, with summary stats per day."""
        rows = self.conn.execute(
            """SELECT
                 date(timestamp) as day,
                 COUNT(*) * ? as total_tracked,
                 SUM(CASE WHEN idle_seconds < ? THEN 1 ELSE 0 END) * ? as total_active,
                 COUNT(DISTINCT app_name) as app_count
               FROM activity
               GROUP BY day
               ORDER BY day DESC""",
            (POLL_INTERVAL_SECONDS, idle_threshold, POLL_INTERVAL_SECONDS),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_top_app_for_date(self, date_str: str, idle_threshold: float = 300) -> str | None:
        """Get the top app for a given date."""
        row = self.conn.execute(
            """SELECT app_name
               FROM activity
               WHERE date(timestamp) = ?
                 AND idle_seconds < ?
               GROUP BY app_name
               ORDER BY COUNT(*) DESC
               LIMIT 1""",
            (date_str, idle_threshold),
        ).fetchone()
        return row["app_name"] if row else None

    def get_today_sample_count(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM activity WHERE date(timestamp) = date('now', 'localtime')"
        ).fetchone()
        return row["cnt"] if row else 0

    # ── Alert management ──

    def add_alert(self, target_type: str, target_name: str, threshold_minutes: int) -> int:
        cursor = self.conn.execute(
            "INSERT INTO alerts (target_type, target_name, threshold) VALUES (?, ?, ?)",
            (target_type, target_name, threshold_minutes),
        )
        self.conn.commit()
        return cursor.lastrowid

    def remove_alert(self, alert_id: int) -> bool:
        cursor = self.conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def list_alerts(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM alerts ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def set_alert_enabled(self, alert_id: int, enabled: bool) -> bool:
        cursor = self.conn.execute(
            "UPDATE alerts SET enabled = ? WHERE id = ?", (int(enabled), alert_id)
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def get_active_alerts(self, today_str: str) -> list[dict]:
        """Get enabled alerts that haven't fired today."""
        rows = self.conn.execute(
            "SELECT * FROM alerts WHERE enabled = 1 AND (last_fired IS NULL OR last_fired != ?)",
            (today_str,),
        ).fetchall()
        return [dict(r) for r in rows]

    def update_alert_threshold(self, alert_id: int, threshold_minutes: int) -> bool:
        cursor = self.conn.execute(
            "UPDATE alerts SET threshold = ? WHERE id = ?", (threshold_minutes, alert_id)
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def update_alert_fired(self, alert_id: int, date_str: str):
        self.conn.execute(
            "UPDATE alerts SET last_fired = ? WHERE id = ?", (date_str, alert_id)
        )
        self.conn.commit()

    def query_today_usage_seconds(self, target_type: str, target_name: str, date_str: str, idle_threshold: float = 300) -> float:
        """Get total active seconds for an app or domain today."""
        if target_type == "app":
            row = self.conn.execute(
                """SELECT COUNT(*) * ? as total_seconds
                   FROM activity
                   WHERE date(timestamp) = ? AND app_name = ? AND idle_seconds < ?""",
                (POLL_INTERVAL_SECONDS, date_str, target_name, idle_threshold),
            ).fetchone()
        else:  # domain
            row = self.conn.execute(
                """SELECT COUNT(*) * ? as total_seconds
                   FROM activity
                   WHERE date(timestamp) = ? AND tab_domain = ? AND idle_seconds < ?""",
                (POLL_INTERVAL_SECONDS, date_str, target_name, idle_threshold),
            ).fetchone()
        return row["total_seconds"] if row and row["total_seconds"] else 0

    # ── Category management ──

    def add_category(self, name: str) -> int:
        cursor = self.conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
        self.conn.commit()
        if cursor.lastrowid:
            return cursor.lastrowid
        row = self.conn.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()
        return row["id"]

    def list_categories(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM categories ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def delete_category(self, cat_id: int) -> bool:
        cursor = self.conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def add_category_rule(self, category_id: int, rule_type: str, pattern: str):
        self.conn.execute(
            "INSERT OR REPLACE INTO category_rules (category_id, rule_type, pattern) VALUES (?, ?, ?)",
            (category_id, rule_type, pattern),
        )
        self.conn.commit()

    def remove_category_rule(self, rule_id: int):
        self.conn.execute("DELETE FROM category_rules WHERE id = ?", (rule_id,))
        self.conn.commit()

    def get_category_rules(self, category_id: int = None) -> list[dict]:
        if category_id:
            rows = self.conn.execute(
                "SELECT cr.*, c.name as category_name FROM category_rules cr "
                "JOIN categories c ON cr.category_id = c.id WHERE cr.category_id = ? ORDER BY cr.pattern",
                (category_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT cr.*, c.name as category_name FROM category_rules cr "
                "JOIN categories c ON cr.category_id = c.id ORDER BY c.name, cr.pattern"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_all_category_mappings(self) -> dict:
        """Return {rule_type -> {pattern -> category_name}}."""
        rules = self.get_category_rules()
        mappings = {"app": {}, "domain": {}}
        for r in rules:
            mappings[r["rule_type"]][r["pattern"]] = r["category_name"]
        return mappings

    def init_default_categories(self):
        """Populate categories and rules from config defaults if empty."""
        from .config import DEFAULT_CATEGORIES, DEFAULT_DOMAIN_CATEGORIES
        existing = self.list_categories()
        if existing:
            return
        for cat_name, apps in DEFAULT_CATEGORIES.items():
            cat_id = self.add_category(cat_name)
            for app in apps:
                self.add_category_rule(cat_id, "app", app)
        for cat_name, domains in DEFAULT_DOMAIN_CATEGORIES.items():
            cat_id = self.add_category(cat_name)
            for domain in domains:
                self.add_category_rule(cat_id, "domain", domain)

    def query_category_summary(self, date_str: str, idle_threshold: float = 300) -> list[dict]:
        """Get time per category for a single day."""
        mappings = self.get_all_category_mappings()
        app_rows = self.query_app_summary(date_str, idle_threshold)
        domain_rows = self.query_domain_summary(date_str, idle_threshold)

        cat_seconds: dict[str, float] = {}
        for row in app_rows:
            cat = mappings["app"].get(row["app_name"], "Other")
            cat_seconds[cat] = cat_seconds.get(cat, 0) + row["total_seconds"]
        for row in domain_rows:
            cat = mappings["domain"].get(row["tab_domain"])
            if cat:
                cat_seconds[cat] = cat_seconds.get(cat, 0) + row["total_seconds"]

        result = [{"category": k, "total_seconds": v} for k, v in cat_seconds.items()]
        result.sort(key=lambda x: x["total_seconds"], reverse=True)
        return result

    def query_range_category_summary(self, start_date: str, end_date: str, idle_threshold: float = 300) -> list[dict]:
        mappings = self.get_all_category_mappings()
        app_rows = self.query_range_app_summary(start_date, end_date, idle_threshold)
        domain_rows = self.query_range_domain_summary(start_date, end_date, idle_threshold)

        cat_seconds: dict[str, float] = {}
        for row in app_rows:
            cat = mappings["app"].get(row["app_name"], "Other")
            cat_seconds[cat] = cat_seconds.get(cat, 0) + row["total_seconds"]
        for row in domain_rows:
            cat = mappings["domain"].get(row["tab_domain"])
            if cat:
                cat_seconds[cat] = cat_seconds.get(cat, 0) + row["total_seconds"]

        result = [{"category": k, "total_seconds": v} for k, v in cat_seconds.items()]
        result.sort(key=lambda x: x["total_seconds"], reverse=True)
        return result

    # ── Goal management ──

    def add_goal(self, goal_type: str, target: str | None, minutes: int) -> int:
        cursor = self.conn.execute(
            "INSERT INTO goals (goal_type, target, minutes) VALUES (?, ?, ?)",
            (goal_type, target, minutes),
        )
        self.conn.commit()
        return cursor.lastrowid

    def list_goals(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM goals ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def remove_goal(self, goal_id: int) -> bool:
        cursor = self.conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def update_goal(self, goal_id: int, minutes: int) -> bool:
        cursor = self.conn.execute("UPDATE goals SET minutes = ? WHERE id = ?", (minutes, goal_id))
        self.conn.commit()
        return cursor.rowcount > 0

    def set_goal_enabled(self, goal_id: int, enabled: bool) -> bool:
        cursor = self.conn.execute("UPDATE goals SET enabled = ? WHERE id = ?", (int(enabled), goal_id))
        self.conn.commit()
        return cursor.rowcount > 0

    def check_goal_progress(self, goal: dict, date_str: str, idle_threshold: float = 300) -> dict:
        """Check progress for a single goal. Returns {goal, current_minutes, target_minutes, pct}."""
        if goal["goal_type"] == "daily_total":
            totals = self.query_day_totals(date_str, idle_threshold)
            current_seconds = totals["total_active"]
        elif goal["goal_type"] == "app":
            current_seconds = self.query_today_usage_seconds("app", goal["target"], date_str, idle_threshold)
        elif goal["goal_type"] == "domain":
            current_seconds = self.query_today_usage_seconds("domain", goal["target"], date_str, idle_threshold)
        elif goal["goal_type"] == "category":
            cat_summary = self.query_category_summary(date_str, idle_threshold)
            current_seconds = 0
            for c in cat_summary:
                if c["category"] == goal["target"]:
                    current_seconds = c["total_seconds"]
                    break
        else:
            current_seconds = 0

        current_minutes = current_seconds / 60
        target_minutes = goal["minutes"]
        pct = min(100, int(current_minutes / target_minutes * 100)) if target_minutes else 0
        return {
            **goal,
            "current_minutes": round(current_minutes, 1),
            "target_minutes": target_minutes,
            "pct": pct,
        }

    # ── Project management ──

    def add_project(self, name: str, color: str = "#3b82f6") -> int:
        cursor = self.conn.execute("INSERT INTO projects (name, color) VALUES (?, ?)", (name, color))
        self.conn.commit()
        return cursor.lastrowid

    def list_projects(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM projects ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def remove_project(self, project_id: int) -> bool:
        cursor = self.conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def add_project_rule(self, project_id: int, rule_type: str, pattern: str):
        self.conn.execute(
            "INSERT OR REPLACE INTO project_rules (project_id, rule_type, pattern) VALUES (?, ?, ?)",
            (project_id, rule_type, pattern),
        )
        self.conn.commit()

    def remove_project_rule(self, rule_id: int):
        self.conn.execute("DELETE FROM project_rules WHERE id = ?", (rule_id,))
        self.conn.commit()

    def get_project_rules(self, project_id: int = None) -> list[dict]:
        if project_id:
            rows = self.conn.execute(
                "SELECT pr.*, p.name as project_name, p.color FROM project_rules pr "
                "JOIN projects p ON pr.project_id = p.id WHERE pr.project_id = ? ORDER BY pr.pattern",
                (project_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT pr.*, p.name as project_name, p.color FROM project_rules pr "
                "JOIN projects p ON pr.project_id = p.id ORDER BY p.name, pr.pattern"
            ).fetchall()
        return [dict(r) for r in rows]

    def query_project_summary(self, date_str: str, idle_threshold: float = 300) -> list[dict]:
        rules = self.get_project_rules()
        project_map = {"app": {}, "domain": {}}
        project_colors = {}
        for r in rules:
            project_map[r["rule_type"]][r["pattern"]] = r["project_name"]
            project_colors[r["project_name"]] = r["color"]

        app_rows = self.query_app_summary(date_str, idle_threshold)
        domain_rows = self.query_domain_summary(date_str, idle_threshold)

        proj_seconds: dict[str, float] = {}
        for row in app_rows:
            proj = project_map["app"].get(row["app_name"])
            if proj:
                proj_seconds[proj] = proj_seconds.get(proj, 0) + row["total_seconds"]
        for row in domain_rows:
            proj = project_map["domain"].get(row["tab_domain"])
            if proj:
                proj_seconds[proj] = proj_seconds.get(proj, 0) + row["total_seconds"]

        result = [
            {"project": k, "total_seconds": v, "color": project_colors.get(k, "#3b82f6")}
            for k, v in proj_seconds.items()
        ]
        result.sort(key=lambda x: x["total_seconds"], reverse=True)
        return result

    def query_range_project_summary(self, start_date: str, end_date: str, idle_threshold: float = 300) -> list[dict]:
        rules = self.get_project_rules()
        project_map = {"app": {}, "domain": {}}
        project_colors = {}
        for r in rules:
            project_map[r["rule_type"]][r["pattern"]] = r["project_name"]
            project_colors[r["project_name"]] = r["color"]

        app_rows = self.query_range_app_summary(start_date, end_date, idle_threshold)
        domain_rows = self.query_range_domain_summary(start_date, end_date, idle_threshold)

        proj_seconds: dict[str, float] = {}
        for row in app_rows:
            proj = project_map["app"].get(row["app_name"])
            if proj:
                proj_seconds[proj] = proj_seconds.get(proj, 0) + row["total_seconds"]
        for row in domain_rows:
            proj = project_map["domain"].get(row["tab_domain"])
            if proj:
                proj_seconds[proj] = proj_seconds.get(proj, 0) + row["total_seconds"]

        result = [
            {"project": k, "total_seconds": v, "color": project_colors.get(k, "#3b82f6")}
            for k, v in proj_seconds.items()
        ]
        result.sort(key=lambda x: x["total_seconds"], reverse=True)
        return result

    # ── Focus mode ──

    def start_focus_session(self, duration_minutes: int, blocked_apps: list[str] = None, blocked_domains: list[str] = None) -> int:
        import json
        cursor = self.conn.execute(
            "INSERT INTO focus_sessions (start_time, duration_minutes, blocked_apps, blocked_domains) VALUES (?, ?, ?, ?)",
            (datetime.now().isoformat(), duration_minutes,
             json.dumps(blocked_apps or []), json.dumps(blocked_domains or [])),
        )
        self.conn.commit()
        return cursor.lastrowid

    def end_focus_session(self, session_id: int):
        self.conn.execute(
            "UPDATE focus_sessions SET end_time = ? WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )
        self.conn.commit()

    def get_active_focus_session(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM focus_sessions WHERE end_time IS NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row:
            import json
            d = dict(row)
            d["blocked_apps"] = json.loads(d["blocked_apps"]) if d["blocked_apps"] else []
            d["blocked_domains"] = json.loads(d["blocked_domains"]) if d["blocked_domains"] else []
            return d
        return None

    # ── Pomodoro ──

    def start_pomodoro(self, duration_minutes: int = 25, break_minutes: int = 5) -> int:
        cursor = self.conn.execute(
            "INSERT INTO pomodoro_sessions (start_time, duration_minutes, break_minutes, session_type) VALUES (?, ?, ?, 'work')",
            (datetime.now().isoformat(), duration_minutes, break_minutes),
        )
        self.conn.commit()
        return cursor.lastrowid

    def complete_pomodoro(self, session_id: int):
        self.conn.execute(
            "UPDATE pomodoro_sessions SET end_time = ?, completed = 1 WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )
        self.conn.commit()

    def cancel_pomodoro(self, session_id: int):
        self.conn.execute(
            "UPDATE pomodoro_sessions SET end_time = ?, completed = 0 WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )
        self.conn.commit()

    def get_active_pomodoro(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM pomodoro_sessions WHERE end_time IS NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def get_today_pomodoros(self, date_str: str = None) -> list[dict]:
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
        rows = self.conn.execute(
            "SELECT * FROM pomodoro_sessions WHERE date(start_time) = ? ORDER BY start_time",
            (date_str,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Streaks ──

    def get_or_create_streak(self, streak_type: str, target: str = None) -> dict:
        row = self.conn.execute(
            "SELECT * FROM streaks WHERE streak_type = ? AND (target = ? OR (target IS NULL AND ? IS NULL))",
            (streak_type, target, target),
        ).fetchone()
        if row:
            return dict(row)
        cursor = self.conn.execute(
            "INSERT INTO streaks (streak_type, target) VALUES (?, ?)",
            (streak_type, target),
        )
        self.conn.commit()
        return {"id": cursor.lastrowid, "streak_type": streak_type, "target": target,
                "current": 0, "best": 0, "last_date": None}

    def update_streak(self, streak_id: int, current: int, best: int, last_date: str):
        self.conn.execute(
            "UPDATE streaks SET current = ?, best = ?, last_date = ? WHERE id = ?",
            (current, best, last_date, streak_id),
        )
        self.conn.commit()

    def list_streaks(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM streaks ORDER BY streak_type, target").fetchall()
        return [dict(r) for r in rows]

    # ── Hourly breakdown for heatmap ──

    def query_hourly_breakdown(self, date_str: str, idle_threshold: float = 300) -> list[dict]:
        """Get active seconds per hour for a single day."""
        rows = self.conn.execute(
            """SELECT CAST(strftime('%H', timestamp) AS INTEGER) as hour,
                      COUNT(*) * ? as active_seconds
               FROM activity
               WHERE date(timestamp) = ? AND idle_seconds < ?
               GROUP BY hour ORDER BY hour""",
            (POLL_INTERVAL_SECONDS, date_str, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_range_hourly_heatmap(self, start_date: str, end_date: str, idle_threshold: float = 300) -> list[dict]:
        """Get active seconds per day+hour for heatmap."""
        rows = self.conn.execute(
            """SELECT date(timestamp) as day,
                      CAST(strftime('%H', timestamp) AS INTEGER) as hour,
                      COUNT(*) * ? as active_seconds
               FROM activity
               WHERE date(timestamp) BETWEEN ? AND ?
                 AND idle_seconds < ?
               GROUP BY day, hour ORDER BY day, hour""",
            (POLL_INTERVAL_SECONDS, start_date, end_date, idle_threshold),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Comparison queries ──

    def query_comparison(self, period1_start: str, period1_end: str,
                         period2_start: str, period2_end: str,
                         idle_threshold: float = 300) -> dict:
        """Compare two periods (e.g., this week vs last week)."""
        t1 = self.query_range_totals(period1_start, period1_end, idle_threshold)
        t2 = self.query_range_totals(period2_start, period2_end, idle_threshold)
        a1 = self.query_range_app_summary(period1_start, period1_end, idle_threshold)
        a2 = self.query_range_app_summary(period2_start, period2_end, idle_threshold)
        return {
            "current": {"totals": t1, "apps": a1, "start": period1_start, "end": period1_end},
            "previous": {"totals": t2, "apps": a2, "start": period2_start, "end": period2_end},
        }

    def close(self):
        self.conn.close()
