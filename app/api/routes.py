import hashlib
import hmac
import json
import time
from collections import deque
from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import sync_settings
from app.db.models import SiteRequest, StoredEmail
from app.sync import client_code, run_sync_and_purge

router = APIRouter(prefix="/api")

_FAILED_AUTH_WINDOW_SECONDS = 60
_MAX_FAILED_AUTH_ATTEMPTS = 5
_failed_auth_times: deque[float] = deque()


def _secret_matches(provided: str, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(
        hashlib.sha256(provided.encode()).digest(),
        hashlib.sha256(expected.encode()).digest(),
    )


async def require_sync_secret(authorization: Annotated[str | None, Header()] = None) -> None:
    now = time.monotonic()
    while _failed_auth_times and (now - _failed_auth_times[0]) > _FAILED_AUTH_WINDOW_SECONDS:
        _failed_auth_times.popleft()
    if len(_failed_auth_times) >= _MAX_FAILED_AUTH_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many failed attempts")

    provided = ""
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    if not _secret_matches(provided, sync_settings.SYNC_JOB_SECRET):
        _failed_auth_times.append(now)
        raise HTTPException(
            status_code=401,
            detail="Sync secret required",
            headers={"WWW-Authenticate": "Bearer"},
        )


class RequestIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str | None = None
    phone: str | None = None
    company_name: str | None = None
    message: str = Field(default="", max_length=5000)
    services: list[str] = Field(default_factory=list)
    budget_range: str | None = None
    preferred_contact: str | None = None
    timezone: str | None = None
    source_page: str | None = None
    utm_source: str | None = None
    website_url: str | None = None

    @field_validator("name")
    @classmethod
    def strip_required(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("This field is required")
        return text

    @field_validator("message", mode="before")
    @classmethod
    def normalize_message(cls, value: object) -> str:
        return "" if value is None else str(value).strip()

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> str | None:
        if value is None:
            return None
        email = str(value).strip().lower()
        if not email:
            return None
        domain = email.split("@")[-1] if "@" in email else ""
        if "@" not in email or "." not in domain:
            raise ValueError("Enter a valid email")
        return email

    @field_validator(
        "phone",
        "company_name",
        "budget_range",
        "preferred_contact",
        "timezone",
        "source_page",
        "utm_source",
        "website_url",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = "".join(character for character in value if character.isdigit())
        if len(digits) < 8:
            raise ValueError("Enter a valid phone number")
        return value[:40]

    @field_validator("services")
    @classmethod
    def clean_services(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = item.strip()
            if text and text not in cleaned:
                cleaned.append(text[:120])
        return cleaned[:12]

    @model_validator(mode="after")
    def require_contact(self) -> "RequestIn":
        if self.website_url:
            return self
        if not self.email and not self.phone:
            raise ValueError("Provide WhatsApp/Phone or Email — at least one is required")
        return self


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    from main import app

    session_factory = app.state.postgres.session()
    async with session_factory() as session:
        yield session


@router.post("/requests", response_model=None)
async def create_request(
    payload: RequestIn,
    session: AsyncSession = Depends(get_session),
) -> JSONResponse:
    if payload.website_url:
        return JSONResponse(status_code=200, content={"ok": True})

    if payload.email:
        existing = await session.execute(
            select(StoredEmail).where(StoredEmail.address == payload.email)
        )
        stored = existing.scalar_one_or_none()
        if stored is None:
            session.add(StoredEmail(address=payload.email, name=payload.name))
        elif payload.name and stored.name != payload.name:
            stored.name = payload.name

    row = SiteRequest(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        company_name=payload.company_name,
        message=payload.message,
        services=json.dumps(payload.services) if payload.services else None,
        budget_range=payload.budget_range,
        preferred_contact=payload.preferred_contact,
        timezone=payload.timezone,
        source_page=payload.source_page,
        utm_source=payload.utm_source,
        lead_status="New",
    )
    session.add(row)
    try:
        await session.commit()
    except Exception as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail="Could not store that request") from exc
    await session.refresh(row)
    return JSONResponse(
        status_code=201,
        content={"ok": True, "client_id": client_code(row.id)},
    )


@router.post("/internal/sync-leads", dependencies=[Depends(require_sync_secret)])
async def trigger_lead_sync() -> dict[str, int | bool]:
    """Protected manual/cron trigger for the hourly sync+digest+purge job. Returns counts only."""
    from main import app

    return await run_sync_and_purge(app.state.postgres.session())
