import asyncio
import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.config import notify_settings

logger = logging.getLogger(__name__)
_tasks: set[asyncio.Task[None]] = set()


def schedule_forward(lead: dict[str, object]) -> None:
    settings = notify_settings
    if not any(
        (
            settings.GOOGLE_SHEETS_WEBHOOK_URL,
            settings.LEAD_NOTIFY_EMAIL and (settings.RESEND_API_KEY or settings.SMTP_HOST),
            settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID,
        )
    ):
        return
    task = asyncio.create_task(_forward(lead))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _forward(lead: dict[str, object]) -> None:
    settings = notify_settings
    async with httpx.AsyncClient(timeout=8) as client:
        if settings.GOOGLE_SHEETS_WEBHOOK_URL:
            await _post(client, "sheets", settings.GOOGLE_SHEETS_WEBHOOK_URL, lead)
        if settings.LEAD_NOTIFY_EMAIL and settings.RESEND_API_KEY:
            await _resend(client, lead)
        elif settings.LEAD_NOTIFY_EMAIL and settings.SMTP_HOST:
            await asyncio.to_thread(_smtp, lead)
        if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
            await _telegram(client, lead)


async def _post(client: httpx.AsyncClient, channel: str, url: str, payload: object) -> None:
    try:
        await client.post(url, json=payload)
    except Exception:
        logger.exception("Lead forward failed for %s", channel)


async def _resend(client: httpx.AsyncClient, lead: dict[str, object]) -> None:
    settings = notify_settings
    sender = settings.SMTP_EMAIL or settings.LEAD_NOTIFY_EMAIL
    body = {
        "from": f"{settings.SMTP_FROM_NAME} <{sender}>",
        "to": [settings.LEAD_NOTIFY_EMAIL],
        "subject": f"New Pinakalp request from {lead.get('name') or 'someone'}",
        "text": _summary(lead),
    }
    try:
        await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            json=body,
        )
    except Exception:
        logger.exception("Lead email forward failed")


def _smtp(lead: dict[str, object]) -> None:
    settings = notify_settings
    message = EmailMessage()
    sender = settings.SMTP_EMAIL or settings.LEAD_NOTIFY_EMAIL
    message["From"] = f"{settings.SMTP_FROM_NAME} <{sender}>"
    message["To"] = settings.LEAD_NOTIFY_EMAIL
    message["Subject"] = f"New Pinakalp request from {lead.get('name') or 'someone'}"
    message.set_content(_summary(lead))
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as smtp:
            smtp.starttls()
            if settings.SMTP_EMAIL and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_EMAIL, settings.SMTP_PASSWORD)
            smtp.send_message(message)
    except Exception:
        logger.exception("Lead SMTP forward failed")


async def _telegram(client: httpx.AsyncClient, lead: dict[str, object]) -> None:
    settings = notify_settings
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        await client.post(
            url,
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": _summary(lead)},
        )
    except Exception:
        logger.exception("Lead Telegram forward failed")


def _summary(lead: dict[str, object]) -> str:
    services = lead.get("services") or []
    service_text = ", ".join(services) if isinstance(services, list) else str(services)
    lines = [
        f"Name: {lead.get('name') or ''}",
        f"Company: {lead.get('company_name') or ''}",
        f"Phone: {lead.get('phone') or ''}",
        f"Email: {lead.get('email') or ''}",
        f"Services: {service_text}",
        f"Budget: {lead.get('budget_range') or ''}",
        f"Preferred contact: {lead.get('preferred_contact') or ''}",
        f"Timezone: {lead.get('timezone') or ''}",
        f"Source: {lead.get('source_page') or ''}",
        f"Campaign: {lead.get('utm_source') or ''}",
        "",
        str(lead.get("message") or ""),
    ]
    return "\n".join(lines)
