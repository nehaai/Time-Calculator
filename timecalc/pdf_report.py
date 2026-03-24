"""PDF report generation for SoThatsWhereMyTimeWent using only standard library."""

import subprocess
import tempfile
from datetime import date
from pathlib import Path

from .config import REPORT_DIR, ensure_dirs
from .db import Database
from .html_report import render_report_html
from .reporter import Reporter


def generate_pdf_report(db: Database, period: str = "week", ref_date: date = None,
                        idle_threshold: float = 300, output_path: Path = None) -> Path:
    """Generate a PDF report by converting HTML to PDF via macOS print system."""
    ensure_dirs()

    reporter = Reporter(db, idle_threshold=idle_threshold)
    if period == "week":
        report = reporter.generate_weekly_report(ref_date)
        label = f"weekly-{report.start_date}"
    elif period == "month":
        report = reporter.generate_monthly_report(ref_date)
        label = f"monthly-{report.start_date}"
    else:
        date_str = (ref_date or date.today()).isoformat()
        report = reporter.generate_daily_report(date_str)
        label = f"daily-{date_str}"

    if report.total_tracked_seconds == 0:
        return None

    html_content = render_report_html(report)

    if output_path is None:
        output_path = REPORT_DIR / f"timecalc-{label}.pdf"

    # Write HTML to temp file
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w") as f:
        f.write(html_content)
        html_path = f.name

    # Use cupsfilter or /usr/sbin/cupsfilter for conversion, falling back to
    # opening in browser for manual print-to-PDF
    try:
        # Try using wkhtmltopdf if available
        result = subprocess.run(
            ["which", "wkhtmltopdf"], capture_output=True, text=True
        )
        if result.returncode == 0:
            subprocess.run(
                ["wkhtmltopdf", "--quiet", html_path, str(output_path)],
                capture_output=True, timeout=30,
            )
            Path(html_path).unlink(missing_ok=True)
            return output_path
    except Exception:
        pass

    try:
        # Try using weasyprint if available
        result = subprocess.run(
            ["python", "-c", "import weasyprint"], capture_output=True
        )
        if result.returncode == 0:
            import weasyprint
            weasyprint.HTML(filename=html_path).write_pdf(str(output_path))
            Path(html_path).unlink(missing_ok=True)
            return output_path
    except Exception:
        pass

    # Fallback: save HTML and open for manual print
    html_output = REPORT_DIR / f"timecalc-{label}.html"
    Path(html_path).rename(html_output)
    subprocess.run(["open", str(html_output)])
    return html_output
