from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.dml import Delete
from sqlalchemy.sql.selectable import Select

import app.api.routes as routes_module
import app.notify as notify_module
import app.sync as sync_module
from app.config import notify_settings, sync_settings
from app.db.models import SiteRequest, StoredEmail
from main import app


class _FakeScalarResult:
    def __init__(self, items: list[object]) -> None:
        self._items = items

    def scalar(self) -> object:
        return self._items[0] if self._items else None

    def scalar_one_or_none(self) -> object | None:
        return self._items[0] if self._items else None

    def scalars(self) -> "_FakeScalarResult":
        return self

    def all(self) -> list[object]:
        return list(self._items)


class _FakeDeleteResult:
    def __init__(self, rowcount: int) -> None:
        self.rowcount = rowcount


class _MemorySession:
    def __init__(self, requests: list[SiteRequest], emails: list[StoredEmail]) -> None:
        self.requests = requests
        self.emails = emails
        self.deleted_tables: list[str] = []

    def add(self, obj: object) -> None:
        if isinstance(obj, StoredEmail):
            self.emails.append(obj)
        elif isinstance(obj, SiteRequest):
            self.requests.append(obj)

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None

    async def refresh(self, _obj: object) -> None:
        return None

    async def execute(self, stmt: object, params: dict[str, object] | None = None):
        raw = str(stmt)
        if "pg_try_advisory_lock" in raw:
            return _FakeScalarResult([True])
        if "pg_advisory_unlock" in raw:
            return _FakeScalarResult([True])

        if isinstance(stmt, Select):
            entity = stmt.column_descriptions[0].get("entity")
            if entity is StoredEmail:
                target_email = None
                if params:
                    target_email = next(iter(params.values()), None)
                matches = [
                    e for e in self.emails if target_email is None or e.address == target_email
                ]
                return _FakeScalarResult(matches)
            if entity is SiteRequest:
                if "summary_emailed_at IS NULL" in raw and "synced_to_sheet_at IS NOT NULL" in raw:
                    return _FakeScalarResult(
                        [
                            r
                            for r in self.requests
                            if r.synced_to_sheet_at is not None and r.summary_emailed_at is None
                        ]
                    )
                if "synced_to_sheet_at IS NULL" in raw:
                    return _FakeScalarResult(
                        [r for r in self.requests if r.synced_to_sheet_at is None]
                    )
                return _FakeScalarResult(list(self.requests))

        if isinstance(stmt, Delete):
            table_name = stmt.table.name
            self.deleted_tables.append(table_name)
            if table_name != "requests":
                raise AssertionError(f"Purge must never delete from {table_name}")
            cutoff = datetime.now(timezone.utc) - timedelta(
                hours=sync_settings.LEAD_RETENTION_HOURS
            )
            require_emailed = "summary_emailed_at IS NOT NULL" in raw
            keep: list[SiteRequest] = []
            removed = 0
            for r in self.requests:
                eligible = (
                    r.synced_to_sheet_at is not None
                    and r.created_at <= cutoff
                    and (not require_emailed or r.summary_emailed_at is not None)
                )
                if eligible:
                    removed += 1
                else:
                    keep.append(r)
            self.requests[:] = keep
            return _FakeDeleteResult(removed)

        return _FakeScalarResult([])

    async def __aenter__(self) -> "_MemorySession":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None


def _make_lead(
    request_id: str,
    age_hours: float,
    services: str = '["AI & Agents"]',
    synced: datetime | None = None,
    emailed: datetime | None = None,
) -> SiteRequest:
    created = datetime.now(timezone.utc) - timedelta(hours=age_hours)
    return SiteRequest(
        id=UUID(request_id),
        created_at=created,
        updated_at=created,
        name="Secret Client Name",
        email="secret@example.com",
        phone="+91 9876543210",
        company_name="Secret Corp",
        message="Top secret project scope",
        services=services,
        synced_to_sheet_at=synced,
        summary_emailed_at=emailed,
    )


@pytest.fixture
def clean_auth_state(monkeypatch: pytest.MonkeyPatch):
    routes_module._failed_auth_times.clear()
    sync_module._last_alert_monotonic = 0.0
    monkeypatch.setattr(sync_settings, "SYNC_JOB_SECRET", "super-secret-sync")
    monkeypatch.setattr(sync_settings, "GOOGLE_SHEETS_WEBHOOK_URL", "https://script.google.com/macros/s/test/exec")
    monkeypatch.setattr(sync_settings, "GOOGLE_SHEETS_WEBHOOK_SECRET", "hook-secret")
    monkeypatch.setattr(sync_settings, "GOOGLE_SHEET_URL", "https://docs.google.com/spreadsheets/d/test")
    monkeypatch.setattr(sync_settings, "LEAD_RETENTION_HOURS", 3)
    monkeypatch.setattr(notify_settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(notify_settings, "LEAD_NOTIFY_EMAIL", "owner@example.com")
    yield
    routes_module._failed_auth_times.clear()


def test_parse_services_handles_invalid_values() -> None:
    assert sync_module.parse_services('{"not":"a list"}') == []
    assert sync_module.parse_services("[1, 2") == []
    assert sync_module.parse_services('["ERP", "AI & Agents"]') == ["ERP", "AI & Agents"]


def test_client_code_uses_random_tail() -> None:
    # Same UUIDv7 timestamp prefix, different random tail.
    a = UUID("01950a3f-8b2c-7e11-9abc-111111111111")
    b = UUID("01950a3f-8b2c-7e11-9abc-222222222222")
    assert sync_module.client_code(a) == "PK-11111111"
    assert sync_module.client_code(b) == "PK-22222222"
    assert sync_module.client_code(a) != sync_module.client_code(b)


@pytest.mark.asyncio
async def test_inbox_read_export_and_patch_routes_are_removed() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        assert (await http.get("/api/requests")).status_code in (404, 405)
        assert (await http.get("/api/requests/export.csv")).status_code in (404, 405)
        assert (await http.get("/api/emails")).status_code in (404, 405)
        patch_res = await http.patch(
            "/api/requests/01950a3f-8b2c-7e11-9abc-111111111111",
            json={"lead_status": "Contacted"},
        )
        assert patch_res.status_code in (404, 405)


@pytest.mark.asyncio
async def test_public_post_stores_request_and_email_and_returns_minimal_response() -> None:
    stored_requests: list[SiteRequest] = []
    stored_emails: list[StoredEmail] = []

    async def _session_override():
        yield _MemorySession(stored_requests, stored_emails)

    app.dependency_overrides[routes_module.get_session] = _session_override
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            invalid = await http.post("/api/requests", json={})
            assert invalid.status_code == 422

            honeypot = await http.post(
                "/api/requests",
                json={"name": "Bot", "email": "bot@example.com", "website_url": "https://spam.example"},
            )
            assert honeypot.status_code == 200
            assert len(stored_requests) == 0

            created = await http.post(
                "/api/requests",
                json={
                    "name": "Ada Lovelace",
                    "email": "ada@example.com",
                    "phone": "+91 9876543210",
                    "services": ["Core Business Software"],
                },
            )
            assert created.status_code == 201
            body = created.json()
            assert body["ok"] is True
            assert body["client_id"].startswith("PK-")
            assert "email" not in body
            assert "phone" not in body
            assert len(stored_requests) == 1
            assert len(stored_emails) == 1
            assert stored_emails[0].address == "ada@example.com"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_internal_sync_auth_and_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
    clean_auth_state: None,
) -> None:
    class _FakePostgres:
        def session(self):
            return lambda: _MemorySession([], [])

    app.state.postgres = _FakePostgres()

    async def _fake_run(_factory):
        return {"synced": 0, "emailed": 0, "purged": 0, "failed": 0, "skipped_locked": False}

    monkeypatch.setattr(routes_module, "run_sync_and_purge", _fake_run)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        assert (await http.post("/api/internal/sync-leads")).status_code == 401
        for _ in range(4):
            bad = await http.post(
                "/api/internal/sync-leads",
                headers={"Authorization": "Bearer wrong"},
            )
            assert bad.status_code == 401
        # 6th attempt inside 60s hits cooldown.
        limited = await http.post(
            "/api/internal/sync-leads",
            headers={"Authorization": "Bearer super-secret-sync"},
        )
        assert limited.status_code == 429

    routes_module._failed_auth_times.clear()
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        ok = await http.post(
            "/api/internal/sync-leads",
            headers={"Authorization": "Bearer super-secret-sync"},
        )
        assert ok.status_code == 200
        assert ok.json() == {
            "synced": 0,
            "emailed": 0,
            "purged": 0,
            "failed": 0,
            "skipped_locked": False,
        }


@pytest.mark.asyncio
async def test_sync_emails_only_client_id_and_departments_and_purges_only_old_synced(
    monkeypatch: pytest.MonkeyPatch,
    clean_auth_state: None,
) -> None:
    old_row = _make_lead("01950a3f-8b2c-7e11-9abc-aaaa11111111", age_hours=4.0, services='["AI & Agents", "Scrapers & Data"]')
    fresh_row = _make_lead("01950a3f-8b2c-7e11-9abc-bbbb22222222", age_hours=1.0, services="[]")
    requests_store = [old_row, fresh_row]
    emails_store = [StoredEmail(address="secret@example.com", name="Secret Client Name")]
    shared_session = _MemorySession(requests_store, emails_store)

    async def _fake_push(rows: list[SiteRequest]) -> set[str]:
        return {str(r.id) for r in rows}

    captured_email: dict[str, str] = {}

    def _fake_send_email(subject: str, body: str) -> bool:
        captured_email["subject"] = subject
        captured_email["body"] = body
        return True

    monkeypatch.setattr(sync_module, "push_batch_to_sheets", _fake_push)
    monkeypatch.setattr(notify_module, "_send_email", _fake_send_email)

    summary = await sync_module.run_sync_and_purge(lambda: shared_session)

    assert summary == {
        "synced": 2,
        "emailed": 2,
        "purged": 1,
        "failed": 0,
        "skipped_locked": False,
    }
    # Only the 4h-old row is purged; the 1h-old row remains, and emails table is untouched.
    assert [str(r.id) for r in requests_store] == ["01950a3f-8b2c-7e11-9abc-bbbb22222222"]
    assert shared_session.deleted_tables == ["requests"]
    assert len(emails_store) == 1

    # Verify zero PII leaked into the hourly summary email.
    body = captured_email["body"]
    assert "PK-11111111" in body
    assert "AI & Agents, Scrapers & Data" in body
    assert "PK-22222222" in body
    assert "General / Unspecified" in body
    for pii in ("Secret Client Name", "secret@example.com", "9876543210", "Secret Corp", "Top secret"):
        assert pii not in body


@pytest.mark.asyncio
async def test_failed_sync_never_purges_old_rows_and_sends_alert(
    monkeypatch: pytest.MonkeyPatch,
    clean_auth_state: None,
) -> None:
    old_row = _make_lead("01950a3f-8b2c-7e11-9abc-cccc33333333", age_hours=10.0)
    requests_store = [old_row]
    shared_session = _MemorySession(requests_store, [])

    async def _failing_push(_rows: list[SiteRequest]) -> set[str]:
        raise RuntimeError("Sheets webhook returned HTTP 503")

    alerts: list[tuple[int, str]] = []

    async def _fake_alert(pending_count: int, reason: str) -> bool:
        alerts.append((pending_count, reason))
        return True

    email_called = False

    async def _fake_summary(_entries, _url="") -> bool:
        nonlocal email_called
        email_called = True
        return True

    monkeypatch.setattr(sync_module, "push_batch_to_sheets", _failing_push)
    monkeypatch.setattr(sync_module, "send_sync_alert", _fake_alert)
    monkeypatch.setattr(sync_module, "send_hourly_summary", _fake_summary)

    summary = await sync_module.run_sync_and_purge(lambda: shared_session)

    assert summary["synced"] == 0
    assert summary["failed"] == 1
    assert summary["purged"] == 0
    assert len(requests_store) == 1
    assert old_row.synced_to_sheet_at is None
    assert old_row.sync_attempts == 1
    assert "HTTP 503" in (old_row.last_sync_error or "")
    assert not email_called
    assert alerts == [(1, "Sheets webhook returned HTTP 503")]


@pytest.mark.asyncio
async def test_partial_confirmation_only_marks_returned_ids(
    monkeypatch: pytest.MonkeyPatch,
    clean_auth_state: None,
) -> None:
    row_ok = _make_lead("01950a3f-8b2c-7e11-9abc-dddd44444444", age_hours=1.0)
    row_missing = _make_lead("01950a3f-8b2c-7e11-9abc-eeee55555555", age_hours=1.0)
    shared_session = _MemorySession([row_ok, row_missing], [])

    async def _partial_push(_rows: list[SiteRequest]) -> set[str]:
        return {str(row_ok.id)}

    monkeypatch.setattr(sync_module, "push_batch_to_sheets", _partial_push)
    monkeypatch.setattr(notify_module, "_send_email", lambda _s, _b: True)

    summary = await sync_module.run_sync_and_purge(lambda: shared_session)
    assert summary["synced"] == 1
    assert summary["failed"] == 1
    assert summary["emailed"] == 1
    assert row_ok.synced_to_sheet_at is not None
    assert row_missing.synced_to_sheet_at is None
    assert row_missing.sync_attempts == 1


def test_multiple_notify_emails_parsed_and_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(notify_settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(notify_settings, "SMTP_PORT", 587)
    monkeypatch.setattr(notify_settings, "SMTP_EMAIL", "pinakalptechnologies@gmail.com")
    monkeypatch.setattr(notify_settings, "SMTP_PASSWORD", "")
    monkeypatch.setattr(
        notify_settings,
        "LEAD_NOTIFY_EMAIL",
        " contact@pinakalptechnologies.com , pinakalptechnologies@gmail.com, , harsh.aniruddha@gmail.com, CONTACT@pinakalptechnologies.com ",
    )

    assert notify_settings.notify_emails == [
        "contact@pinakalptechnologies.com",
        "pinakalptechnologies@gmail.com",
        "harsh.aniruddha@gmail.com",
    ]
    assert notify_settings.smtp_configured is True

    sent_messages: list[object] = []

    class _FakeSmtp:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> "_FakeSmtp":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def starttls(self) -> None:
            return None

        def login(self, *_args: object) -> None:
            return None

        def send_message(self, msg: object) -> None:
            sent_messages.append(msg)

    monkeypatch.setattr(notify_module.smtplib, "SMTP", _FakeSmtp)
    assert notify_module._send_email("Test", "Body") is True
    assert len(sent_messages) == 1
    assert sent_messages[0]["To"] == (
        "contact@pinakalptechnologies.com, "
        "pinakalptechnologies@gmail.com, "
        "harsh.aniruddha@gmail.com"
    )

