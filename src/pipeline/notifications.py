"""Email notifications for the weekly pipeline via SMTP."""

import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


def send_pipeline_notification(pipeline_result, config):
    """Send email notification with pipeline results."""
    notif = config.get("notifications", {})

    # Check if we should send
    status = pipeline_result["overall_status"]
    if status == "success" and not notif.get("send_on_success", True):
        return
    if status == "warning" and not notif.get("send_on_warning", True):
        return

    smtp_user = os.getenv("PIPELINE_SMTP_USER", "")
    smtp_pass = os.getenv("PIPELINE_SMTP_PASS", "")
    alert_email = os.getenv("PIPELINE_ALERT_EMAIL", "")

    if not smtp_user or not smtp_pass or not alert_email:
        logger.warning("SMTP credentials not configured — skipping email notification")
        logger.warning("Set PIPELINE_SMTP_USER, PIPELINE_SMTP_PASS, PIPELINE_ALERT_EMAIL")
        return

    subject = _build_subject(pipeline_result)
    body = _build_body(pipeline_result)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = alert_email
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(notif.get("smtp_host", "smtp.gmail.com"),
                          notif.get("smtp_port", 587)) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        logger.info(f"Notification sent to {alert_email}")
    except Exception as e:
        logger.error(f"Failed to send notification: {e}")


def _build_subject(result):
    icons = {
        "success": "[OK]",
        "warning": "[WARN]",
        "partial": "[PARTIAL]",
        "failure": "[FAIL]",
    }
    icon = icons.get(result["overall_status"], "[??]")
    date = result["started_at"].strftime("%Y-%m-%d")
    return f"{icon} Pipeline hebdomadaire - {date}"


def _build_body(result):
    lines = []
    lines.append(f"Pipeline hebdomadaire - {result['started_at'].strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"Status: {result['overall_status'].upper()}")
    lines.append(f"Duration: {result['total_duration']:.0f}s")
    lines.append(f"Total cost: ${result['total_cost_usd']:.2f}")
    lines.append("")

    # Step-by-step summary
    lines.append(f"{'Step':<20s} {'Status':<10s} {'Duration':<10s} {'Cost':<8s}")
    lines.append("-" * 50)

    for step in result["steps"]:
        duration = f"{step['duration_seconds']:.0f}s"
        cost = f"${step['api_cost_usd']:.2f}"
        lines.append(f"{step['step_name']:<20s} {step['status']:<10s} {duration:<10s} {cost:<8s}")

    lines.append("")

    # Key metrics from each step
    for step in result["steps"]:
        if step.get("metrics"):
            lines.append(f"--- {step['step_name']} ---")
            for k, v in step["metrics"].items():
                if not k.startswith("_"):
                    lines.append(f"  {k}: {v}")

    # Errors and warnings
    all_errors = []
    all_warnings = []
    for step in result["steps"]:
        for e in step.get("errors", []):
            all_errors.append(f"  [{step['step_name']}] {e}")
        for w in step.get("warnings", []):
            all_warnings.append(f"  [{step['step_name']}] {w}")

    if all_errors:
        lines.append("")
        lines.append("ERRORS:")
        lines.extend(all_errors)

    if all_warnings:
        lines.append("")
        lines.append("WARNINGS:")
        lines.extend(all_warnings)

    return "\n".join(lines)
