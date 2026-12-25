import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
from sqlalchemy import and_, delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import notify_settings, sync_settings
from app.db.models import SiteRequest
from app.notify import send_hourly_summary, send_sync_alert

logger = logging.getLogger(__name__)

# Stable 64-bit lock key for multi-worker serialization across FastAPI processes.
_ADVISORY_LOCK_KEY = 724910331
_ALERT_COOLDOWN_SECONDS = 3600

_process_lock = asyncio.Lock()
_last_alert_monotonic: float = 0.0


def client_code(request_id: UUID) -> str:
    """Short readable client ID derived from UUIDv7 random tail (avoids timestamp collisions)."""
    return f"PK-{request_id.hex[-8:].upper()}"


def parse_services(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


def build_sheet_row(row: SiteRequest) -> dict[str, object]:
    return {
        "id": str(row.id),
        "client_id": client_code(row.id),
        "created_at": row.created_at.astimezone(timezone.utc).isoformat(),
        "lead_status": row.lead_status or "New",
        "name": row.name,
        "company_name": row.company_name or "",
        "phone": row.phone or "",
        "email": row.email or "",
        "services": parse_services(row.services),
        "budget_range": row.budget_range or "",
        "preferred_contact": row.preferred_contact or "",
        "timezone": row.timezone or "",
        "source_page": row.source_page or "",
        "utm_source": row.utm_source or "",
        "message": row.message or "",
    }


async def push_batch_to_sheets(rows: list[SiteRequest]) -> set[str]:
    """POST a batch of leads to Google Apps Script and return confirmed UUID strings."""
    if not rows:
        return set()
    payload = {
        "secret": sync_settings.GOOGLE_SHEETS_WEBHOOK_SECRET,
        "leads": [build_sheet_row(row) for row in rows],
    }
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.post(sync_settings.GOOGLE_SHEETS_WEBHOOK_URL, json=payload)

    if response.status_code != 200:
        raise RuntimeError(f"Sheets webhook returned HTTP {response.status_code}")

    try:
        body = response.json()
    except ValueError as exc:
        raise RuntimeError("Sheets webhook returned non-JSON response") from exc

    if not isinstance(body, dict) or body.get("ok") is not True:
        error = body.get("error", "unexpected response") if isinstance(body, dict) else "invalid body"
        raise RuntimeError(f"Sheets webhook rejected batch: {error}")

    raw_ids = body.get("synced_ids")
    if not isinstance(raw_ids, list):
        raise RuntimeError("Sheets webhook missing synced_ids list")

    expected = {str(row.id) for row in rows}
    return {str(item) for item in raw_ids if str(item) in expected}


async def _maybe_send_failure_alert(pending_count: int, reason: str) -> None:
    global _last_alert_monotonic
    now_mono = time.monotonic()
    if _last_alert_monotonic and (now_mono - _last_alert_monotonic) < _ALERT_COOLDOWN_SECONDS:
        return
    sent = await send_sync_alert(pending_count, reason)
    if sent:
        _last_alert_monotonic = now_mono


async def run_sync_and_purge(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, int | bool]:
    """Run one serialized sync -> PII-free digest -> safe 3h purge cycle."""
    result: dict[str, int | bool] = {
        "synced": 0,
        "emailed": 0,
        "purged": 0,
        "failed": 0,
        "skipped_locked": False,
    }

    if _process_lock.locked():
        result["skipped_locked"] = True
        return result

    async with _process_lock:
        async with session_factory() as lock_session:
            lock_acquired = False
            try:
                lock_row = await lock_session.execute(
                    text("SELECT pg_try_advisory_lock(:key)"),
                    {"key": _ADVISORY_LOCK_KEY},
                )
                lock_acquired = bool(lock_row.scalar())
                if not lock_acquired:
                    result["skipped_locked"] = True
                    return result

                now = datetime.now(timezone.utc)

                # 1. Batch push unsynced leads to Google Sheets.
                async with session_factory() as session:
                    pending_rows = list(
                        (
                            await session.execute(
                                select(SiteRequest)
                                .where(SiteRequest.synced_to_sheet_at.is_(None))
                                .order_by(SiteRequest.created_at.asc())
                                .limit(sync_settings.SYNC_BATCH_SIZE)
                            )
                        )
                        .scalars()
                        .all()
                    )

                    if pending_rows:
                        if not sync_settings.sheets_configured:
                            logger.warning(
                                "Google Sheets webhook not configured; %d request(s) left unsynced",
                                len(pending_rows),
                            )
                        else:
                            try:
                                confirmed_ids = await push_batch_to_sheets(pending_rows)
                                for row in pending_rows:
                                    if str(row.id) in confirmed_ids:
                                        row.synced_to_sheet_at = now
                                        row.last_sync_error = None
                                        result["synced"] = int(result["synced"]) + 1
                                    else:
                                        row.sync_attempts = (row.sync_attempts or 0) + 1
                                        row.last_sync_error = "Row ID missing from webhook confirmation"
                                        result["failed"] = int(result["failed"]) + 1
                                await session.commit()
                                if int(result["failed"]) > 0:
                                    await _maybe_send_failure_alert(
                                        int(result["failed"]),
                                        "One or more row IDs were not confirmed by Google Sheets",
                                    )
                            except Exception as exc:
                                err_text = str(exc)[:300]
                                logger.error("Google Sheets batch sync failed: %s", err_text)
                                for row in pending_rows:
                                    row.sync_attempts = (row.sync_attempts or 0) + 1
                                    row.last_sync_error = err_text
                                result["failed"] = len(pending_rows)
                                await session.commit()
                                await _maybe_send_failure_alert(len(pending_rows), err_text)

                # 2. Send one PII-free hourly summary email for newly synced rows.
                async with session_factory() as session:
                    to_email = list(
                        (
                            await session.execute(
                                select(SiteRequest)
                                .where(
                                    and_(
                                        SiteRequest.synced_to_sheet_at.is_not(None),
                                        SiteRequest.summary_emailed_at.is_(None),
                                    )
                                )
                                .order_by(SiteRequest.created_at.asc())
                            )
                        )
                        .scalars()
                        .all()
                    )

                    if to_email:
                        if not notify_settings.smtp_configured:
                            logger.warning(
                                "SMTP not configured; %d synced request(s) awaiting summary email",
                                len(to_email),
                            )
                        else:
                            entries = [
                                (client_code(row.id), parse_services(row.services))
                                for row in to_email
                            ]
                            sent = await send_hourly_summary(entries, sync_settings.GOOGLE_SHEET_URL)
                            if sent:
                                emailed_at = datetime.now(timezone.utc)
                                for row in to_email:
                                    row.summary_emailed_at = emailed_at
                                await session.commit()
                                result["emailed"] = len(to_email)

                # 3. Permanently purge ONLY confirmed-synced (and emailed, if SMTP configured)
                # rows older than LEAD_RETENTION_HOURS. StoredEmail (`emails`) is NEVER touched.
                cutoff = datetime.now(timezone.utc) - timedelta(
                    hours=sync_settings.LEAD_RETENTION_HOURS
                )
                conditions = [
                    SiteRequest.synced_to_sheet_at.is_not(None),
                    SiteRequest.created_at <= cutoff,
                ]
                if notify_settings.smtp_configured:
                    conditions.append(SiteRequest.summary_emailed_at.is_not(None))

                async with session_factory() as session:
                    delete_result = await session.execute(
                        delete(SiteRequest).where(and_(*conditions))
                    )
                    await session.commit()
                    result["purged"] = int(delete_result.rowcount or 0)

                logger.info("Lead sync cycle finished: %s", result)
                return result
            finally:
                if lock_acquired:
                    try:
                        await lock_session.execute(
                            text("SELECT pg_advisory_unlock(:key)"),
                            {"key": _ADVISORY_LOCK_KEY},
                        )
                    except Exception:
                        logger.exception("Failed to release sync advisory lock")


async def hourly_sync_loop(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Background task started from FastAPI lifespan."""
    try:
        delay = max(0, sync_settings.SYNC_STARTUP_DELAY_SECONDS)
        if delay:
            await asyncio.sleep(delay)
        interval = max(60, sync_settings.SYNC_INTERVAL_SECONDS)
        while True:
            try:
                await run_sync_and_purge(session_factory)
            except Exception:
                logger.exception("Unhandled error in hourly lead sync loop")
            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        logger.info("Hourly lead sync loop cancelled")
        raise
