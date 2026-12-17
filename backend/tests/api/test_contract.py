from unittest.mock import AsyncMock, MagicMock, patch

from httpx import ASGITransport, AsyncClient

from backend.app.application.services.auth_service import (
    AuthService,
    AuthTokens,
    LoginSuccess,
)
from backend.app.domain.models.user import UserRole
from backend.app.infrastructure.db import database
from backend.app.main import create_app
from backend.app.shared.logging_config import get_structured_logger


def client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=create_app(), raise_app_exceptions=False),
        base_url="http://test",
    )


async def test_commit_before_success() -> None:
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.commit.side_effect = RuntimeError("commit failed")
    result = LoginSuccess(MagicMock(id=1, role=UserRole.ADMIN), AuthTokens("a", "b"))
    with (
        patch.object(database, "get_session_factory", return_value=lambda: session),
        patch.object(AuthService, "login", return_value=result),
    ):
        async with client() as http:
            resp = await http.post(
                "/auth/login", json={"username": "test", "password": "test"}
            )
    assert resp.status_code == 500 and not resp.cookies
    assert resp.json()["error"] == "internal_server_error"
    session.rollback.assert_awaited_once()


async def test_validation_never_echoes_input() -> None:
    marker = "invalid_password_sample"
    logger = get_structured_logger().logger
    events = []
    sink = logger.add(lambda msg: events.append(str(msg.record)))
    try:
        async with client() as http:
            resp = await http.post(
                "/auth/change-password", json={"new_password": marker}
            )
        assert resp.status_code == 422
        assert marker not in resp.text
        assert events and marker not in str(events)
    finally:
        logger.remove(sink)


async def test_http_contract() -> None:
    async with client() as http:
        for url, code in [
            ("/health", 200),
            ("/version", 200),
            ("/missing", 404),
            ("/auth/me", 401),
            ("/admin/users", 401),
        ]:
            resp = await http.get(url)
            assert resp.status_code == code
            if code >= 400:
                assert resp.json()["request_id"] == resp.headers["x-request-id"]
        login = (await http.get("/openapi.json")).json()["paths"]["/auth/login"]
        assert "403" in login["post"]["responses"]
