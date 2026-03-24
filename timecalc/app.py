"""Native desktop app launcher for SoThatsWhereMyTimeWent using pywebview."""

import logging
import os
import sys
import threading

import webview

from .config import PID_FILE, ensure_dirs
from .daemon import read_pid
from .live_server import DashboardHandler
from http.server import HTTPServer

logger = logging.getLogger(__name__)

PORT = 7777
IDLE_THRESHOLD = 300


def start_tracker_thread():
    """Start the tracker in a daemon thread if not already running."""
    existing = read_pid()
    if existing:
        logger.info("Tracker already running (PID %s), skipping.", existing)
        return None

    from .db import Database
    from .tracker import Tracker

    db = Database()
    tracker = Tracker(db)
    PID_FILE.write_text(str(os.getpid()))

    t = threading.Thread(target=tracker.start, daemon=True)
    t.start()
    logger.info("Tracker started in background thread.")
    return tracker


def start_server_thread(port, idle_threshold):
    """Start the HTTP dashboard server in a daemon thread."""
    DashboardHandler.idle_threshold = idle_threshold

    # Try the requested port, fall back if in use
    for p in [port, port + 1, port + 2]:
        try:
            server = HTTPServer(("127.0.0.1", p), DashboardHandler)
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            logger.info("Dashboard server started on port %d.", p)
            return server, p
        except OSError:
            logger.warning("Port %d in use, trying next...", p)

    raise RuntimeError(f"Could not start server on ports {port}-{port+2}")


def main(port=PORT, idle_threshold=IDLE_THRESHOLD):
    """Launch the native desktop app."""
    ensure_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    # Start tracker
    tracker = start_tracker_thread()

    # Start HTTP server
    server, actual_port = start_server_thread(port, idle_threshold)

    # Open native window (must be on main thread for macOS)
    window = webview.create_window(
        "SoThatsWhereMyTimeWent",
        url=f"http://127.0.0.1:{actual_port}",
        width=1100,
        height=800,
        min_size=(800, 600),
    )
    webview.start()  # Blocks until window is closed

    # Cleanup
    logger.info("Window closed. Cleaning up...")
    server.shutdown()
    if tracker:
        tracker.stop()
        PID_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
