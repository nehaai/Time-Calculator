"""Daemon process management for SoThatsWhereMyTimeWent tracker."""

import logging
import os
import signal
import subprocess
import sys
import time

from .config import LOG_FILE, PID_FILE, ensure_dirs

logger = logging.getLogger(__name__)


def _is_pid_alive(pid: int) -> bool:
    """Check if a process with the given PID is running."""
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def read_pid() -> int | None:
    """Read PID from the PID file, or None if not found / stale."""
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text().strip())
        if _is_pid_alive(pid):
            return pid
        # Stale PID file — process is gone
        PID_FILE.unlink(missing_ok=True)
        return None
    except (ValueError, OSError):
        PID_FILE.unlink(missing_ok=True)
        return None


def start_daemon() -> int:
    """Start the tracker as a background daemon process.

    Returns the PID of the new process.
    Raises RuntimeError if tracker is already running.
    """
    existing = read_pid()
    if existing:
        raise RuntimeError(f"Tracker is already running (PID: {existing})")

    ensure_dirs()

    # Launch a detached subprocess running the tracker
    log_fd = open(LOG_FILE, "a")
    proc = subprocess.Popen(
        [sys.executable, "-m", "timecalc.cli", "start", "--foreground"],
        stdout=log_fd,
        stderr=log_fd,
        start_new_session=True,
    )

    # Write PID file
    PID_FILE.write_text(str(proc.pid))
    return proc.pid


def stop_daemon() -> bool:
    """Stop the running tracker daemon.

    Returns True if stopped successfully, False if not running.
    """
    pid = read_pid()
    if not pid:
        return False

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        PID_FILE.unlink(missing_ok=True)
        return False

    # Wait up to 5 seconds for graceful shutdown
    for _ in range(50):
        if not _is_pid_alive(pid):
            break
        time.sleep(0.1)

    PID_FILE.unlink(missing_ok=True)
    return True


def get_status() -> dict | None:
    """Get tracker status. Returns dict with pid/start info, or None if not running."""
    pid = read_pid()
    if not pid:
        return None

    return {"pid": pid, "pid_file": str(PID_FILE)}
