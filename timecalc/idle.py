"""Idle time detection via macOS IOKit."""

import re
import subprocess


def get_idle_seconds() -> float:
    """Get seconds since last user input (keyboard/mouse).

    Parses HIDIdleTime from ioreg (value in nanoseconds).
    Returns 0.0 on any error (conservative: assumes user is active).
    """
    try:
        result = subprocess.run(
            ["ioreg", "-c", "IOHIDSystem", "-d", "4"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            return 0.0

        match = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', result.stdout)
        if match:
            nanoseconds = int(match.group(1))
            return nanoseconds / 1_000_000_000
        return 0.0
    except Exception:
        return 0.0
