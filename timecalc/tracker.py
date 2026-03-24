"""Core polling loop for SoThatsWhereMyTimeWent."""

import logging
import signal
import threading
import time
from datetime import datetime
from urllib.parse import urlparse

from .applescript import get_browser_tab, get_frontmost_app
from .config import BROWSERS, IDLE_THRESHOLD_SECONDS, POLL_INTERVAL_SECONDS, BREAK_REMINDER_SECONDS
from .db import Database
from .idle import get_idle_seconds
from .alerts import check_alerts, send_notification
from .models import ActivitySample

logger = logging.getLogger(__name__)

# Check alerts every N poll cycles (~30 seconds at default 3s interval)
ALERT_CHECK_EVERY = 10


class Tracker:
    def __init__(self, db: Database, poll_interval: float | None = None):
        self.db = db
        self.poll_interval = poll_interval or POLL_INTERVAL_SECONDS
        self.running = False
        self.session_id = None
        self._poll_count = 0
        self._continuous_active_seconds = 0
        self._break_reminded = False

    def start(self):
        """Begin tracking. Sets up signal handlers and enters the poll loop."""
        import os

        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, self._handle_signal)
            signal.signal(signal.SIGINT, self._handle_signal)

        self.session_id = self.db.start_session(os.getpid())
        logger.info("Tracking started (session %d, PID %d)", self.session_id, os.getpid())

        self.running = True
        self._run_loop()

    def stop(self):
        """Stop the polling loop gracefully."""
        self.running = False
        if self.session_id:
            self.db.end_session(self.session_id)
            logger.info("Tracking stopped (session %d)", self.session_id)

    def _handle_signal(self, signum, frame):
        logger.info("Received signal %d, stopping...", signum)
        self.stop()

    def poll_once(self) -> ActivitySample | None:
        """Perform a single poll: get active app, browser tab, idle state."""
        now = datetime.now()
        idle_secs = get_idle_seconds()
        is_idle = idle_secs >= IDLE_THRESHOLD_SECONDS

        app_name = get_frontmost_app()
        if not app_name:
            return None

        is_browser = app_name in BROWSERS
        tab_url = None
        tab_title = None
        tab_domain = None

        if is_browser:
            tab_url, tab_title = get_browser_tab(app_name)
            if tab_url:
                try:
                    parsed = urlparse(tab_url)
                    tab_domain = parsed.netloc
                    # Strip www. prefix for cleaner grouping
                    if tab_domain.startswith("www."):
                        tab_domain = tab_domain[4:]
                except Exception:
                    pass

        return ActivitySample(
            timestamp=now,
            app_name=app_name,
            is_browser=is_browser,
            tab_url=tab_url,
            tab_title=tab_title,
            tab_domain=tab_domain,
            is_idle=is_idle,
            idle_seconds=idle_secs,
        )

    def _run_loop(self):
        """Main polling loop with consistent timing."""
        while self.running:
            start = time.monotonic()

            try:
                sample = self.poll_once()
                if sample:
                    self.db.insert_sample(sample)

                    # Break reminder tracking
                    if not sample.is_idle:
                        self._continuous_active_seconds += self.poll_interval
                        if (self._continuous_active_seconds >= BREAK_REMINDER_SECONDS
                                and not self._break_reminded):
                            hours = int(self._continuous_active_seconds // 3600)
                            mins = int((self._continuous_active_seconds % 3600) // 60)
                            send_notification(
                                "Time for a Break!",
                                f"You've been working for {hours}h {mins}m straight. Take a short break!"
                            )
                            self._break_reminded = True
                    else:
                        # Reset on idle
                        if self._continuous_active_seconds > 0:
                            self._continuous_active_seconds = 0
                            self._break_reminded = False

                    # Focus mode check
                    self._check_focus_mode(sample)

                # Periodically check usage alerts
                self._poll_count += 1
                if self._poll_count >= ALERT_CHECK_EVERY:
                    self._poll_count = 0
                    try:
                        check_alerts(self.db)
                    except Exception:
                        logger.exception("Error checking alerts")

                    # Check pomodoro completion
                    self._check_pomodoro()
            except Exception:
                logger.exception("Error during poll")

            elapsed = time.monotonic() - start
            sleep_time = max(0, self.poll_interval - elapsed)
            time.sleep(sleep_time)

    def _check_focus_mode(self, sample: ActivitySample):
        """Check if current app/domain is blocked during focus mode."""
        focus = self.db.get_active_focus_session()
        if not focus:
            return

        # Check if focus session has expired
        start = datetime.fromisoformat(focus["start_time"])
        elapsed_minutes = (datetime.now() - start).total_seconds() / 60
        if elapsed_minutes >= focus["duration_minutes"]:
            self.db.end_focus_session(focus["id"])
            send_notification("Focus Session Complete", f"Your {focus['duration_minutes']}m focus session is done!")
            return

        # Check blocked apps
        if sample.app_name in focus.get("blocked_apps", []):
            send_notification(
                "Focus Mode Active",
                f"{sample.app_name} is blocked during your focus session!"
            )
        # Check blocked domains
        if sample.tab_domain and sample.tab_domain in focus.get("blocked_domains", []):
            send_notification(
                "Focus Mode Active",
                f"{sample.tab_domain} is blocked during your focus session!"
            )

    def _check_pomodoro(self):
        """Check if active pomodoro has completed."""
        pomo = self.db.get_active_pomodoro()
        if not pomo:
            return
        start = datetime.fromisoformat(pomo["start_time"])
        elapsed_minutes = (datetime.now() - start).total_seconds() / 60
        if elapsed_minutes >= pomo["duration_minutes"]:
            self.db.complete_pomodoro(pomo["id"])
            if pomo["session_type"] == "work":
                send_notification(
                    "Pomodoro Complete!",
                    f"Great work! Take a {pomo['break_minutes']}m break."
                )
            else:
                send_notification("Break Over!", "Time to get back to work!")
