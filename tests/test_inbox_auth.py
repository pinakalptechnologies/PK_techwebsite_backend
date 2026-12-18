import pytest
from httpx import ASGITransport, AsyncClient

from app.api.inbox_auth import inbox_settings
from app.api.routes import get_session, to_out
from app.db.models import SiteRequest
from main import app


class _Scalars:
    def all(self) -> list[object]:
        return []


class _Result:
    def scalars(self) -> _Scalars:
        return _Scalars()


class _Session:
    async def execute(self, *_args: object, **_kwargs: object) -> _Result:
        return _Result()


async def _session_override():
    yield _Session()


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(inbox_settings, "INBOX_TOKEN", "correct-token")
    app.dependency_overrides[get_session] = _session_override
    yield ASGITransport(app=app)
    app.dependency_overrides.clear()


def test_to_out_ignores_object_services() -> None:
    row = SiteRequest(name="Ada", message="Hello", services='{"not":"a list"}')
    assert to_out(row).services == []


def test_to_out_ignores_broken_services() -> None:
    row = SiteRequest(name="Ada", message="Hello", services="[1, 2")
    assert to_out(row).services == []


def test_to_out_keeps_service_list() -> None:
    row = SiteRequest(name="Ada", message="Hello", services='["ERP"]')
    assert to_out(row).services == ["ERP"]


@pytest.mark.asyncio
async def test_requests_require_token(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.get("/api/requests")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_requests_reject_wrong_token(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.get("/api/requests", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_requests_accept_token(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.get(
            "/api/requests",
            headers={"Authorization": "Bearer correct-token"},
        )
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_public_post_is_not_unauthorized(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.post("/api/requests", json={})
    assert response.status_code == 422
