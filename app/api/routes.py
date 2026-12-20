import csv
import io
import json
from collections.abc import AsyncGenerator
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.inbox_auth import require_inbox_token
from app.db.models import SiteRequest, StoredEmail
from app.notify import schedule_forward

router = APIRouter(prefix="/api")

LEAD_STATUSES = {
    "New",
    "Contacted",
    "Call Booked",
    "Proposal Sent",
    "Won",
    "Lost",
}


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

    @field_validator("phone", "company_name", "budget_range", "preferred_contact", "timezone", "source_page", "utm_source", "website_url", mode="before")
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


class RequestPatch(BaseModel):
    lead_status: str | None = None
    notes: str | None = None

    @field_validator("lead_status")
    @classmethod
    def check_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value not in LEAD_STATUSES:
            allowed = ", ".join(sorted(LEAD_STATUSES))
            raise ValueError(f"lead_status must be one of: {allowed}")
        return value

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class EmailOut(BaseModel):
    id: UUID
    address: str
    name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RequestOut(BaseModel):
    id: UUID
    name: str
    email: str | None
    message: str
    status: str
    created_at: datetime
    company_name: str | None = None
    phone: str | None = None
    services: list[str] = Field(default_factory=list)
    budget_range: str | None = None
    preferred_contact: str | None = None
    timezone: str | None = None
    source_page: str | None = None
    utm_source: str | None = None
    lead_status: str = "New"
    notes: str | None = None


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    from main import app

    session_factory = app.state.postgres.session()
    async with session_factory() as session:
        yield session


def to_out(row: SiteRequest) -> RequestOut:
    services: list[str] = []
    if row.services:
        try:
            parsed = json.loads(row.services)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            services = [str(item) for item in parsed]
    return RequestOut(
        id=row.id,
        name=row.name,
        email=row.email,
        message=row.message,
        status=row.status,
        created_at=row.created_at,
        company_name=row.company_name,
        phone=row.phone,
        services=services,
        budget_range=row.budget_range,
        preferred_contact=row.preferred_contact,
        timezone=row.timezone,
        source_page=row.source_page,
        utm_source=row.utm_source,
        lead_status=row.lead_status or "New",
        notes=row.notes,
    )


def lead_payload(row: SiteRequest) -> dict[str, object]:
    body = to_out(row)
    return body.model_dump(mode="json")


@router.get("/emails", response_model=list[EmailOut], dependencies=[Depends(require_inbox_token)])
async def list_emails(session: AsyncSession = Depends(get_session)) -> list[StoredEmail]:
    result = await session.execute(select(StoredEmail).order_by(StoredEmail.created_at.desc()))
    return list(result.scalars().all())


@router.get("/requests", response_model=list[RequestOut], dependencies=[Depends(require_inbox_token)])
async def list_requests(session: AsyncSession = Depends(get_session)) -> list[RequestOut]:
    result = await session.execute(select(SiteRequest).order_by(SiteRequest.created_at.desc()))
    return [to_out(row) for row in result.scalars().all()]


@router.get("/requests/export.csv", dependencies=[Depends(require_inbox_token)])
async def export_requests(session: AsyncSession = Depends(get_session)) -> Response:
    result = await session.execute(select(SiteRequest).order_by(SiteRequest.created_at.desc()))
    rows = list(result.scalars().all())
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Date",
            "Status",
            "Name",
            "Company",
            "Phone",
            "Email",
            "Services",
            "Budget",
            "Preferred contact",
            "Timezone",
            "Source",
            "Campaign",
            "Message",
            "Notes",
        ]
    )
    for row in rows:
        body = to_out(row)
        writer.writerow(
            [
                body.created_at.isoformat(),
                body.lead_status,
                body.name,
                body.company_name or "",
                body.phone or "",
                body.email or "",
                ", ".join(body.services),
                body.budget_range or "",
                body.preferred_contact or "",
                body.timezone or "",
                body.source_page or "",
                body.utm_source or "",
                body.message,
                body.notes or "",
            ]
        )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pinakalp-requests.csv"'},
    )


@router.post("/requests", response_model=None)
async def create_request(
    payload: RequestIn,
    session: AsyncSession = Depends(get_session),
) -> Response | RequestOut:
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
    schedule_forward(lead_payload(row))
    return JSONResponse(status_code=201, content=to_out(row).model_dump(mode="json"))


@router.patch(
    "/requests/{request_id}",
    response_model=RequestOut,
    dependencies=[Depends(require_inbox_token)],
)
async def update_request(
    request_id: UUID,
    payload: RequestPatch,
    session: AsyncSession = Depends(get_session),
) -> RequestOut:
    result = await session.execute(select(SiteRequest).where(SiteRequest.id == request_id))
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if payload.lead_status is not None:
        row.lead_status = payload.lead_status
    if payload.notes is not None:
        row.notes = payload.notes or None
    await session.commit()
    await session.refresh(row)
    return to_out(row)
