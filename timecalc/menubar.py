"""macOS menubar widget for SoThatsWhereMyTimeWent using osascript."""

import subprocess
import threading
import time
from datetime import date

from .db import Database
from .reporter import format_duration


def _run_osascript(script: str):
    """Run an AppleScript snippet."""
    try:
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
    except Exception:
        pass


def show_menubar_notification(db: Database, idle_threshold: float = 300):
    """Show a notification with today's stats (can be called periodically)."""
    today_str = date.today().isoformat()
    totals = db.query_day_totals(today_str, idle_threshold)
    active = format_duration(totals["total_active"] or 0)
    top = db.query_top_app_for_date(today_str, idle_threshold)
    top_str = f" | Top: {top}" if top else ""

    script = (
        f'display notification "Active: {active}{top_str}" '
        f'with title "SoThatsWhereMyTimeWent" sound name "Pop"'
    )
    _run_osascript(script)


def run_menubar_daemon(db: Database, update_interval: int = 60, idle_threshold: float = 300):
    """Run a simple menubar-style daemon that periodically shows stats.

    Since a true NSStatusBar requires PyObjC, this uses a lightweight approach:
    - Periodically updates a small status file
    - Can be queried by `timecalc status` or the dashboard

    For a native menubar experience, install rumps:
        pip install rumps
    """
    try:
        import rumps
        _run_rumps_menubar(db, update_interval, idle_threshold)
    except ImportError:
        _run_simple_menubar(db, update_interval, idle_threshold)


def _run_simple_menubar(db: Database, update_interval: int, idle_threshold: float):
    """Fallback: writes stats to a file and sends periodic notifications."""
    from .config import DATA_DIR

    status_file = DATA_DIR / "menubar_status.txt"
    print(f"Menubar status file: {status_file}")
    print(f"Updating every {update_interval}s. Press Ctrl+C to stop.")
    print("Tip: Install 'rumps' for a native menubar icon: pip install rumps")

    try:
        while True:
            today_str = date.today().isoformat()
            totals = db.query_day_totals(today_str, idle_threshold)
            active = format_duration(totals["total_active"] or 0)
            top = db.query_top_app_for_date(today_str, idle_threshold)

            status = f"Active: {active}"
            if top:
                status += f" | Top: {top}"

            status_file.write_text(status)
            time.sleep(update_interval)
    except KeyboardInterrupt:
        status_file.unlink(missing_ok=True)


def _run_rumps_menubar(db: Database, update_interval: int, idle_threshold: float):
    """Native macOS menubar using rumps."""
    import rumps

    class TimeCalcMenuBar(rumps.App):
        def __init__(self):
            super().__init__("SoThatsWhereMyTimeWent", quit_button=None)
            self.db = db
            self.idle_threshold = idle_threshold
            self.timer = rumps.Timer(self.update_title, update_interval)
            self.timer.start()
            self.update_title(None)

        def update_title(self, _):
            today_str = date.today().isoformat()
            totals = self.db.query_day_totals(today_str, self.idle_threshold)
            active = format_duration(totals["total_active"] or 0)
            self.title = f"⏱ {active}"

            top = self.db.query_top_app_for_date(today_str, self.idle_threshold)
            apps = self.db.query_app_summary(today_str, self.idle_threshold)

            self.menu.clear()
            self.menu = [
                rumps.MenuItem(f"Today: {active}", callback=None),
                None,  # separator
            ]
            for app in apps[:5]:
                t = format_duration(app["total_seconds"])
                self.menu.add(rumps.MenuItem(f"{app['app_name']}: {t}"))
            self.menu.add(None)
            self.menu.add(rumps.MenuItem("Open Dashboard", callback=self.open_dashboard))
            self.menu.add(rumps.MenuItem("Quit", callback=rumps.quit_application))

        def open_dashboard(self, _):
            import webbrowser
            webbrowser.open("http://127.0.0.1:7777")

    app = TimeCalcMenuBar()
    app.run()
