from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.application.exceptions import (
    ForbiddenError,
    UnauthorizedError,
    UsernameTakenError,
    UserNotFoundError,
)
from backend.app.application.services.admin_users_service import AdminUsersService
from backend.app.application.services.auth_service import AuthService
from backend.app.config import get_config
from backend.app.domain.models.user import UserRole
from backend.app.infrastructure.repositories.user_repository import DuplicateUsername
from backend.app.security.passwords import hash_async, validate_password, verify_async


@pytest.fixture
def deps() -> dict:
    return dict(
        users=AsyncMock(), sessions=AsyncMock(), audit=AsyncMock(), config=get_config()
    )


async def test_missing_user_does_not_mutate(deps: dict) -> None:
    service = AdminUsersService(**deps)
    service.users.lock.return_value = None
    with pytest.raises(UserNotFoundError):
        await service.set_role(user_id=9, role=UserRole.USER, actor_id=1)
    with pytest.raises(UserNotFoundError):
        await service.set_active(user_id=9, is_active=False, actor_id=1)
    service.sessions.revoke_all.assert_not_awaited()
    service.audit.log.assert_not_awaited()


async def test_duplicated_insert_uses_stable_error(deps: dict) -> None:
    service = AdminUsersService(**deps)
    service.users.get_by_username.return_value = None
    service.users.add.side_effect = DuplicateUsername
    with pytest.raises(UsernameTakenError):
        await service.create_user(username="sample", role=UserRole.USER, actor_id=1)
    service.audit.log.assert_not_awaited()


async def test_generated_password_is_never_persisted(deps: dict) -> None:
    service = AdminUsersService(**deps)
    service.users.get_by_username.return_value = None
    user, password = await service.create_user(
        username="sample", role=UserRole.USER, actor_id=1
    )
    assert user.force_password_change and await verify_async(
        password, user.password_hash
    )
    assert password not in str(vars(user)) and password not in str(
        service.audit.log.call_args
    )


def test_generator_can_be_disabled(deps: dict) -> None:
    validate_password(AuthService(**deps).generate_password())
    cfg = get_config()
    deps["config"] = replace(
        cfg, security=replace(cfg.security, allow_password_generator_endpoint=False)
    )
    with pytest.raises(ForbiddenError):
        AuthService(**deps).generate_password()


async def test_normal_password_change_revokes_sessions(deps: dict) -> None:
    svc = AuthService(**deps)
    user = SimpleNamespace(
        id=1, password_hash=await hash_async("OldPassword!1"), is_active=True
    )
    svc.users.lock.return_value = user
    params = dict(
        new_password="NewPassword!2", change_password_token=None, current_user=user
    )
    with pytest.raises(UnauthorizedError):
        await svc.change_password(current_password="invalid", **params)
    svc.sessions.revoke_all.assert_not_awaited()
    assert await svc.change_password(current_password="OldPassword!1", **params)
    svc.sessions.revoke_all.assert_awaited_once_with(1)
    assert await verify_async("NewPassword!2", user.password_hash)


async def test_logout_handles_stale_or_missing_cookie(deps: dict) -> None:
    svc = AuthService(**deps)
    await svc.logout(None)
    await svc.logout("malformed")
    svc.sessions.consume.assert_not_awaited()
