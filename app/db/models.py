from datetime import datetime

from sqlalchemy import DateTime, Integer, Text
from sqlmodel import Field

from app.db.base import Entity


class StoredEmail(Entity, table=True):
    __tablename__ = "emails"

    address: str = Field(max_length=320, unique=True, index=True)
    name: str = Field(default="", max_length=200)


class SiteRequest(Entity, table=True):
    __tablename__ = "requests"

    name: str = Field(max_length=200)
    email: str | None = Field(default=None, max_length=320, index=True)
    message: str = Field(sa_type=Text)
    status: str = Field(default="new", max_length=32)
    company_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    services: str | None = Field(default=None, sa_type=Text)
    budget_range: str | None = Field(default=None, max_length=80)
    preferred_contact: str | None = Field(default=None, max_length=32)
    timezone: str | None = Field(default=None, max_length=80)
    source_page: str | None = Field(default=None, max_length=200)
    utm_source: str | None = Field(default=None, max_length=200)
    lead_status: str = Field(default="New", max_length=32)
    notes: str | None = Field(default=None, sa_type=Text)
    synced_to_sheet_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
        index=True,
    )
    summary_emailed_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),
    )
    sync_attempts: int = Field(
        default=0,
        sa_type=Integer,
        sa_column_kwargs={"server_default": "0", "nullable": False},
    )
    last_sync_error: str | None = Field(default=None, sa_type=Text)
