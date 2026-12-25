import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.config import notify_settings

logger = logging.getLogger(__name__)


def _send_email(subject: str, body: str) -> bool:
    settings = notify_settings
    if not settings.smtp_configured:
        return False

    recipients = settings.notify_emails
    sender = settings.SMTP_EMAIL or recipients[0]
    message = EmailMessage()
    message["From"] = f"{settings.SMTP_FROM_NAME} <{sender}>"
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(body)

    try:
        if settings.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
                if settings.SMTP_EMAIL and settings.SMTP_PASSWORD:
                    smtp.login(settings.SMTP_EMAIL, settings.SMTP_PASSWORD)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
                smtp.starttls()
                if settings.SMTP_EMAIL and settings.SMTP_PASSWORD:
                    smtp.login(settings.SMTP_EMAIL, settings.SMTP_PASSWORD)
                smtp.send_message(message)
        return True
    except Exception:
        logger.exception("SMTP email send failed")
        return False


async def send_hourly_summary(
    entries: list[tuple[str, list[str]]],
    sheet_url: str = "",
) -> bool:
    """Send a PII-free hourly digest containing only client IDs and departments."""
    if not entries or not notify_settings.smtp_configured:
        return False

    count = len(entries)
    noun = "enquiry" if count == 1 else "enquiries"
    subject = f"Pinakalp: {count} new {noun} synced to Google Sheets"

    lines = [
        f"{count} new {noun} synced to Google Sheets.",
        "",
    ]
    for code, services in entries:
        departments = ", ".join(services) if services else "General / Unspecified"
        lines.append(f"- {code} — {departments}")

    if sheet_url.strip():
        lines.extend(["", f"Google Sheet: {sheet_url.strip()}"])

    return await asyncio.to_thread(_send_email, subject, "\n".join(lines))


async def send_sync_alert(pending_count: int, reason: str) -> bool:
    """Send a PII-free alert when Google Sheets offload fails."""
    if not notify_settings.smtp_configured:
        return False

    subject = f"Pinakalp alert: Google Sheets sync failed ({pending_count} pending)"
    body = "\n".join(
        [
            "The hourly Google Sheets lead offload failed.",
            f"Pending unsynced rows: {pending_count}",
            f"Reason: {reason[:300]}",
            "",
            "No client rows were deleted. Pending rows will be retried on the next run.",
        ]
    )
    return await asyncio.to_thread(_send_email, subject, body)
