"""AppleScript wrappers for detecting active app and browser tabs on macOS."""

import logging
import subprocess

from .config import BROWSERS

logger = logging.getLogger(__name__)

# Track warnings we've already logged to avoid spam
_warned = set()


def _run_osascript(script: str, timeout: float = 5) -> str | None:
    """Run an AppleScript and return stripped stdout, or None on failure."""
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            stderr = result.stderr.strip()
            # Log known errors only once
            if "Not authorized" in stderr and "auth" not in _warned:
                _warned.add("auth")
                logger.warning(
                    "Not authorized to send Apple events. "
                    "Grant accessibility access in System Settings > Privacy & Security > Accessibility."
                )
            return None
        output = result.stdout.strip()
        return output if output else None
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None


def get_frontmost_app() -> str | None:
    """Return the name of the frontmost application."""
    return _run_osascript(
        'tell application "System Events" to get name of first application process whose frontmost is true'
    )


def get_chrome_tab(app_name: str = "Google Chrome") -> tuple[str | None, str | None]:
    """Return (url, title) for a Chromium-based browser's active tab."""
    url = _run_osascript(
        f'tell application "{app_name}" to get URL of active tab of front window'
    )
    title = _run_osascript(
        f'tell application "{app_name}" to get title of active tab of front window'
    )
    return url, title


def get_safari_tab() -> tuple[str | None, str | None]:
    """Return (url, title) for Safari's front document."""
    url = _run_osascript('tell application "Safari" to get URL of front document')
    title = _run_osascript('tell application "Safari" to get name of front document')
    return url, title


def get_window_title(process_name: str) -> str | None:
    """Fallback: get the front window title via System Events."""
    return _run_osascript(
        f'tell application "System Events" to get name of front window of application process "{process_name}"'
    )


def get_browser_tab(app_name: str) -> tuple[str | None, str | None]:
    """Get (url, title) for the given browser app. Returns (None, None) on failure."""
    browser_type = BROWSERS.get(app_name)
    if not browser_type:
        return None, None

    if browser_type == "chromium":
        return get_chrome_tab(app_name)
    elif browser_type == "safari":
        return get_safari_tab()
    elif browser_type == "title_fallback":
        # Firefox, Arc — no URL access, use window title
        title = get_window_title(app_name)
        return None, title

    return None, None
