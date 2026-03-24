"""Email report sender for SoThatsWhereMyTimeWent."""

import smtplib
import ssl
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path

from .config import DATA_DIR, ensure_dirs
from .db import Database
from .export import export_daily_csv, export_range_csv
from .html_report import render_report_html
from .reporter import Reporter, format_duration, get_week_range, get_month_range


# SMTP config stored in a simple file
SMTP_CONFIG_PATH = DATA_DIR / "email_config.json"
RECIPIENTS_PATH = DATA_DIR / "email_recipients.json"


def load_smtp_config() -> dict | None:
    """Load saved SMTP configuration."""
    import json
    if SMTP_CONFIG_PATH.exists():
        try:
            return json.loads(SMTP_CONFIG_PATH.read_text())
        except Exception:
            return None
    return None


def save_smtp_config(config: dict):
    """Save SMTP configuration."""
    import json
    ensure_dirs()
    SMTP_CONFIG_PATH.write_text(json.dumps(config, indent=2))


def delete_smtp_config():
    """Remove saved SMTP config."""
    SMTP_CONFIG_PATH.unlink(missing_ok=True)


# ── Recipient management ──

def load_recipients() -> list[dict]:
    """Load saved recipients list. Each entry: {email, name, added_on, last_sent, send_count}."""
    import json
    if RECIPIENTS_PATH.exists():
        try:
            return json.loads(RECIPIENTS_PATH.read_text())
        except Exception:
            return []
    return []


def save_recipients(recipients: list[dict]):
    """Save recipients list."""
    import json
    ensure_dirs()
    RECIPIENTS_PATH.write_text(json.dumps(recipients, indent=2))


def add_recipient(email: str, name: str = "") -> list[dict]:
    """Add a recipient. Returns updated list."""
    recipients = load_recipients()
    # Don't add duplicates
    for r in recipients:
        if r["email"].lower() == email.lower():
            if name:
                r["name"] = name
            save_recipients(recipients)
            return recipients
    recipients.append({
        "email": email,
        "name": name,
        "added_on": date.today().isoformat(),
        "last_sent": None,
        "send_count": 0,
    })
    save_recipients(recipients)
    return recipients


def remove_recipient(email: str) -> list[dict]:
    """Remove a recipient by email. Returns updated list."""
    recipients = load_recipients()
    recipients = [r for r in recipients if r["email"].lower() != email.lower()]
    save_recipients(recipients)
    return recipients


def _record_send(email: str):
    """Update last_sent and send_count for a recipient."""
    recipients = load_recipients()
    for r in recipients:
        if r["email"].lower() == email.lower():
            r["last_sent"] = date.today().isoformat()
            r["send_count"] = r.get("send_count", 0) + 1
            break
    save_recipients(recipients)


def send_report_email(
    to_email: str,
    period: str = "day",
    date_str: str = None,
    attach_csv: bool = True,
    smtp_config: dict = None,
    idle_threshold: float = 300,
) -> str:
    """Send a report via email.

    Args:
        to_email: Recipient email address
        period: 'day', 'week', or 'month'
        date_str: Date string for daily reports
        attach_csv: Whether to attach a CSV file
        smtp_config: SMTP settings dict with keys:
            smtp_host, smtp_port, smtp_user, smtp_password, from_email
        idle_threshold: Idle threshold in seconds

    Returns:
        Success/error message string
    """
    if not smtp_config:
        smtp_config = load_smtp_config()
    if not smtp_config:
        return "No email configuration found. Please set up SMTP settings first."

    db = Database()
    reporter = Reporter(db, idle_threshold=idle_threshold)

    # Generate report
    if period == "week":
        report = reporter.generate_weekly_report()
        subject = f"SoThatsWhereMyTimeWent Weekly Report — {report.date}"
        start, end = get_week_range()
        csv_path = export_range_csv(db, start, end, "week", idle_threshold) if attach_csv else None
    elif period == "month":
        report = reporter.generate_monthly_report()
        subject = f"SoThatsWhereMyTimeWent Monthly Report — {report.date}"
        start, end = get_month_range()
        csv_path = export_range_csv(db, start, end, "month", idle_threshold) if attach_csv else None
    else:
        if not date_str:
            date_str = date.today().isoformat()
        report = reporter.generate_daily_report(date_str)
        subject = f"SoThatsWhereMyTimeWent Report — {date_str}"
        csv_path = export_daily_csv(db, date_str, idle_threshold) if attach_csv else None

    db.close()

    if report.total_tracked_seconds == 0:
        return f"No data to send for {period} report."

    # Render HTML
    html_body = render_report_html(report)

    # Build plain text summary
    text_body = f"""SoThatsWhereMyTimeWent Report — {report.date}

Active Time: {format_duration(report.total_active_seconds)}
Idle Time: {format_duration(report.total_idle_seconds)}
Total Tracked: {format_duration(report.total_tracked_seconds)}

Top Apps:
"""
    for app in report.apps[:10]:
        pct = (app.total_seconds / report.total_active_seconds * 100) if report.total_active_seconds else 0
        text_body += f"  {app.app_name}: {format_duration(app.total_seconds)} ({pct:.0f}%)\n"

    # Build email
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_config.get("from_email", smtp_config.get("smtp_user", ""))
    msg["To"] = to_email

    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    # Attach CSV if requested
    if attach_csv and csv_path and csv_path.exists():
        with open(csv_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename={csv_path.name}")
            msg.attach(part)

    # Send
    try:
        host = smtp_config["smtp_host"]
        port = int(smtp_config.get("smtp_port", 587))
        user = smtp_config.get("smtp_user", "")
        password = smtp_config.get("smtp_password", "")

        if port == 465:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, context=context) as server:
                if user and password:
                    server.login(user, password)
                server.sendmail(msg["From"], [to_email], msg.as_string())
        else:
            with smtplib.SMTP(host, port) as server:
                server.starttls()
                if user and password:
                    server.login(user, password)
                server.sendmail(msg["From"], [to_email], msg.as_string())

        # Track recipient
        add_recipient(to_email)
        _record_send(to_email)
        return f"Report sent to {to_email}!"
    except Exception as e:
        return f"Failed to send email: {e}"
