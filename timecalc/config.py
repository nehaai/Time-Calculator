"""Configuration constants for SoThatsWhereMyTimeWent."""

import sys
from pathlib import Path

# Paths
DATA_DIR = Path.home() / ".timecalc"
DB_PATH = DATA_DIR / "timecalc.db"
PID_FILE = DATA_DIR / "tracker.pid"
LOG_FILE = DATA_DIR / "tracker.log"
REPORT_DIR = DATA_DIR / "reports"
EXPORT_DIR = DATA_DIR / "exports"

# Polling
POLL_INTERVAL_SECONDS = 3

# Idle detection threshold (seconds). Samples with idle >= this are excluded
# from "active time" in reports. Can be overridden via CLI.
IDLE_THRESHOLD_SECONDS = 300  # 5 minutes

# Break reminder: remind after this many seconds of continuous work
BREAK_REMINDER_SECONDS = 7200  # 2 hours

# Recognized browsers and their type (determines how tab info is fetched)
BROWSERS = {
    "Google Chrome": "chromium",
    "Brave Browser": "chromium",
    "Arc": "title_fallback",
    "Microsoft Edge": "chromium",
    "Safari": "safari",
    "Firefox": "title_fallback",
}

# Default category mappings for common apps
DEFAULT_CATEGORIES = {
    "Work": [
        "Code", "Visual Studio Code", "Xcode", "IntelliJ IDEA", "PyCharm",
        "Terminal", "iTerm2", "Warp", "Sublime Text", "Atom", "Vim",
        "Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint",
        "Numbers", "Pages", "Keynote", "Notion", "Obsidian",
        "Figma", "Sketch", "Adobe Photoshop", "Adobe Illustrator",
        "Postman", "Docker Desktop", "TablePlus", "DataGrip",
    ],
    "Communication": [
        "Slack", "Microsoft Teams", "Zoom", "Discord", "Messages",
        "Mail", "Spark", "Outlook", "Telegram", "WhatsApp",
    ],
    "Social": [
        "Twitter", "Facebook", "Instagram", "TikTok", "Reddit",
    ],
    "Entertainment": [
        "Spotify", "Music", "Netflix", "YouTube", "VLC",
        "QuickTime Player", "IINA", "Podcasts",
    ],
    "Browsing": [
        "Google Chrome", "Brave Browser", "Safari", "Firefox",
        "Arc", "Microsoft Edge",
    ],
    "Utilities": [
        "Finder", "Preview", "Calculator", "Activity Monitor",
        "System Preferences", "System Settings", "TextEdit",
    ],
}

# Default domain categories
DEFAULT_DOMAIN_CATEGORIES = {
    "Work": [
        "github.com", "gitlab.com", "bitbucket.org", "stackoverflow.com",
        "docs.google.com", "notion.so", "figma.com", "linear.app",
        "jira.atlassian.com", "confluence.atlassian.com",
    ],
    "Communication": [
        "mail.google.com", "outlook.live.com", "slack.com",
    ],
    "Social": [
        "twitter.com", "x.com", "facebook.com", "instagram.com",
        "reddit.com", "tiktok.com", "linkedin.com",
    ],
    "Entertainment": [
        "youtube.com", "netflix.com", "twitch.tv", "spotify.com",
        "boardgamesarena.com",
    ],
    "Shopping": [
        "amazon.com", "flipkart.com", "myntra.com",
    ],
    "News": [
        "news.ycombinator.com", "techcrunch.com", "theverge.com",
    ],
}


def get_resource_path(relative_path):
    """Get the correct path to a resource, works both in dev and bundled app."""
    if getattr(sys, 'frozen', False):
        # PyInstaller: check _MEIPASS first, then Resources/timecalc/
        meipass = getattr(sys, '_MEIPASS', None)
        if meipass:
            candidate = Path(meipass) / "timecalc" / relative_path
            if candidate.exists():
                return candidate
        base = Path(sys.executable).parent.parent / "Resources" / "timecalc"
    else:
        base = Path(__file__).parent
    return base / relative_path


def ensure_dirs():
    """Create data directories if they don't exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
