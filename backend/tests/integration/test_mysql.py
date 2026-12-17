import asyncio
import os
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect

from backend.app.application.security.bootstrap_admin import ensure_admin_user_from_env
from backend.app.config import get_config
from backend.app.infrastructure.db.database import (
    close_database,
    get_engine,
    get_session_factory,
)
from backend.app.infrastructure.repositories.audit_repository import AuditRepository
from backend.app.infrastructure.repositories.user_repository import UserRepository
from backend.app.main import create_app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("COMMON_TEST_PASSWORD"),
        reason="Requires disposable common_test database",
    ),
]


def client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=create_app(), client=(str(uuid4()), 80)),
        base_url="http://test",
    )


@pytest.fixture(autouse=True)
async def isolated() -> AsyncIterator[None]:
    db = get_config().database
    assert (db.host, db.db_name, db.user) == ("127.0.0.1", "common_test", "common_test")
    assert db.db_port != 3306
    try:
        yield
    finally:
        await close_database()


async def login_admin(http: AsyncClient) -> None:
    sec = get_config().security
    response = await http.post(
        "/auth/login",
        json={
            "username": sec.bootstrap_admin_username,
            "password": sec.bootstrap_admin_password,
        },
    )
    assert response.status_code == 200


async def test_migrated_schema() -> None:
    async with get_engine().connect() as conn:
        cols = await conn.run_sync(lambda c: inspect(c).get_columns("users"))
        assert "temporary_password" not in {c["name"] for c in cols}
    async with client() as http:
        assert (await http.get("/ready")).status_code == 200


async def test_bootstrap_and_sessions() -> None:
    from backend.app.application.security.maintenance import reset_admin

    await asyncio.gather(ensure_admin_user_from_env(), ensure_admin_user_from_env())
    await reset_admin(get_config().security.bootstrap_admin_password)
    async with client() as admin, client() as user:
        await login_admin(admin)
        name = uuid4().hex
        results = await asyncio.gather(
            *(admin.post("/admin/users", json={"username": name}) for _ in range(2))
        )
        assert sorted(r.status_code for r in results) == [200, 409]
        created = next(r.json() for r in results if r.status_code == 200)
        assert len((await admin.get("/admin/users?limit=1")).json()) == 1
        response = await user.post(
            "/auth/login",
            json={"username": name, "password": created["temporary_password"]},
        )
        assert response.status_code == 403 and not user.cookies
        payload = {
            "new_password": "Fixture#2026",
            "change_password_token": response.json()["change_password_token"],
        }
        changed = await asyncio.gather(
            *(user.post("/auth/change-password", json=payload) for _ in range(2))
        )
        assert sorted(r.status_code for r in changed) == [200, 401]
        assert (
            await user.post(
                "/auth/login",
                json={"username": name, "password": payload["new_password"]},
            )
        ).status_code == 200
        assert (await user.get("/admin/users")).status_code == 403
        async with client() as second:
            second.cookies.update(user.cookies)
            assert (await second.get("/auth/me")).status_code == 200
            assert (await user.post("/auth/refresh")).status_code == 200
            assert (await second.post("/auth/refresh")).status_code == 401
            assert (await second.get("/auth/me")).status_code == 401
            second.cookies.update(user.cookies)
            assert (await user.post("/auth/logout")).status_code == 200
            assert (await second.get("/auth/me")).status_code == 401
        await user.post(
            "/auth/login", json={"username": name, "password": payload["new_password"]}
        )
        assert (await user.get("/auth/me")).status_code == 200
        path = f"/admin/users/{created['id']}"
        assert (
            await admin.patch(path + "/role", json={"role": "admin"})
        ).status_code == 200
        assert (await user.get("/auth/me")).status_code == 401
        assert (
            await admin.patch(path + "/active", json={"is_active": False})
        ).status_code == 200
        assert (
            await user.post(
                "/auth/login",
                json={"username": name, "password": payload["new_password"]},
            )
        ).status_code == 401
        uid = (await admin.get("/auth/me")).json()["user_id"]
        await admin.patch(f"/admin/users/{uid}/active", json={"is_active": False})
        await ensure_admin_user_from_env()
        async with get_session_factory()() as db:
            account = await UserRepository(db).get_by_id(uid)
            assert account and not account.is_active
        await reset_admin(get_config().security.bootstrap_admin_password)


async def test_failures_persist_and_block() -> None:
    async with client() as http:
        for _ in range(get_config().security.login_attempts_limit):
            res = await http.post(
                "/auth/login", json={"username": "missing", "password": "bad"}
            )
            assert res.status_code == 401
        assert (
            await http.post(
                "/auth/login", json={"username": "missing", "password": "bad"}
            )
        ).status_code == 429
    async with get_session_factory()() as db:
        actions = [a.action for a in await AuditRepository(db).list_recent(limit=6)]
        assert actions == ["login_blocked"] + ["login_failed"] * 5


async def test_write_rolls_back_when_audit_fails() -> None:
    from unittest.mock import patch

    from backend.app.application.security.maintenance import reset_admin

    await ensure_admin_user_from_env()
    await reset_admin(get_config().security.bootstrap_admin_password)
    async with client() as admin:
        await login_admin(admin)
        name = uuid4().hex
        with patch.object(AuditRepository, "create", side_effect=RuntimeError("audit")):
            with pytest.raises(RuntimeError, match="audit"):
                await admin.post("/admin/users", json={"username": name})
        async with get_session_factory()() as db:
            assert await UserRepository(db).get_by_username(name) is None
