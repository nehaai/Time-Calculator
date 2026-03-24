"""macOS LaunchAgent management for auto-starting SoThatsWhereMyTimeWent on login."""

import subprocess
import sys
from pathlib import Path

from .config import DATA_DIR

PLIST_NAME = "com.timecalc.tracker.plist"
LAUNCH_AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"


def _plist_path() -> Path:
    return LAUNCH_AGENTS_DIR / PLIST_NAME


def _generate_plist() -> str:
    python_path = sys.executable
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.timecalc.tracker</string>
    <key>ProgramArguments</key>
    <array>
        <string>{python_path}</string>
        <string>-m</string>
        <string>timecalc.cli</string>
        <string>start</string>
        <string>--foreground</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{DATA_DIR}/tracker-stdout.log</string>
    <key>StandardErrorPath</key>
    <string>{DATA_DIR}/tracker-stderr.log</string>
</dict>
</plist>
"""


def install_launchagent():
    """Install the LaunchAgent plist and load it."""
    LAUNCH_AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    plist = _plist_path()
    plist.write_text(_generate_plist())
    subprocess.run(["launchctl", "load", str(plist)], check=False)


def uninstall_launchagent():
    """Unload and remove the LaunchAgent plist."""
    plist = _plist_path()
    if plist.exists():
        subprocess.run(["launchctl", "unload", str(plist)], check=False)
        plist.unlink(missing_ok=True)
