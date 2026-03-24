"""Usage alert checker for SoThatsWhereMyTimeWent."""

import logging
import subprocess
from datetime import date

from .db import Database

logger = logging.getLogger(__name__)


def send_notification(title: str, message: str):
    """Send a macOS notification via osascript."""
    script = f'display notification "{message}" with title "{title}" sound name "Glass"'
    try:
        subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            timeout=5,
        )
    except Exception:
        logger.exception("Failed to send notification")


# Keep backward compat alias
_send_notification = send_notification


def _format_minutes(minutes: int) -> str:
    if minutes >= 60:
        h = minutes // 60
        m = minutes % 60
        return f"{h}h {m}m" if m else f"{h}h"
    return f"{minutes}m"


def check_alerts(db: Database):
    """Check all active alerts against today's usage. Fire notifications for exceeded thresholds."""
    today_str = date.today().isoformat()
    alerts = db.get_active_alerts(today_str)

    for alert in alerts:
        try:
            usage_seconds = db.query_today_usage_seconds(
                alert["target_type"], alert["target_name"], today_str
            )
            usage_minutes = usage_seconds / 60
            threshold = alert["threshold"]

            if usage_minutes >= threshold:
                target = alert["target_name"]
                kind = "app" if alert["target_type"] == "app" else "website"
                formatted = _format_minutes(int(usage_minutes))

                _send_notification(
                    "SoThatsWhereMyTimeWent Alert",
                    f"You've spent {formatted} on {target} today (limit: {_format_minutes(threshold)})",
                )
                db.update_alert_fired(alert["id"], today_str)
                logger.info(
                    "Alert fired: %s %s — %s used, threshold %dm",
                    kind, target, formatted, threshold,
                )
        except Exception:
            logger.exception("Error checking alert %d", alert["id"])
