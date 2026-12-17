import io
from unittest.mock import AsyncMock, patch

from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import URL

from backend.app.main import create_app


async def test_database_unavailable() -> None:
    with patch("backend.app.application.health.probe", AsyncMock(side_effect=OSError)):
        async with AsyncClient(
            transport=ASGITransport(app=create_app()), base_url="http://test"
        ) as http:
            assert (await http.get("/health")).status_code == 200
            res = await http.get("/ready")
            assert res.status_code == 503
            assert res.json()["error"] == "unavailable"


def test_offline_migration_escapes_database_password() -> None:
    output = io.StringIO()
    config = Config("backend/alembic.ini", output_buffer=output)
    url = URL.create(
        "mysql+aiomysql",
        username="test",
        password="fixture@%",
        host="localhost",
        database="common_test",
    )
    with patch(
        "backend.app.infrastructure.db.database.build_database_url", return_value=url
    ):
        command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "DROP COLUMN temporary_password" in sql
    assert "CREATE TABLE auth_grants" in sql
