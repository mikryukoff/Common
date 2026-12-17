from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.application.exceptions import ForbiddenError, UnauthorizedError
from backend.app.application.security.audit_service import AuditService, record_denial
from backend.app.application.services.admin_users_service import AdminUsersService
from backend.app.application.services.auth_service import AuthService
from backend.app.config import Config, get_config
from backend.app.domain.models.user import UserRole
from backend.app.infrastructure.db.database import get_async_session
from backend.app.infrastructure.db.models.user import UserORM
from backend.app.infrastructure.repositories.audit_repository import AuditRepository
from backend.app.infrastructure.repositories.session_repository import SessionRepository
from backend.app.infrastructure.repositories.user_repository import UserRepository
from backend.app.security.file_encryption import FileEncryptionService
from backend.app.security.tokens import ACCESS_COOKIE_NAME, decode_access_token

# Finish commit before FastAPI sends the successful response.
DbSession = Annotated[AsyncSession, Depends(get_async_session, scope="function")]


def get_sessions(session: DbSession) -> SessionRepository:
    return SessionRepository(session)


def get_user_repository(
    session: DbSession,
) -> UserRepository:
    return UserRepository(session)


def get_audit_repository(
    session: DbSession,
) -> AuditRepository:
    return AuditRepository(session)


def get_audit_service(
    repo: AuditRepository = Depends(get_audit_repository),
) -> AuditService:
    return AuditService(repo=repo)


def get_auth_service(
    users: UserRepository = Depends(get_user_repository),
    sessions: SessionRepository = Depends(get_sessions),
    audit: AuditService = Depends(get_audit_service),
    config: Config = Depends(get_config),
) -> AuthService:
    return AuthService(sessions=sessions, users=users, audit=audit, config=config)


def get_admin_users_service(
    users: UserRepository = Depends(get_user_repository),
    sessions: SessionRepository = Depends(get_sessions),
    audit: AuditService = Depends(get_audit_service),
    config: Config = Depends(get_config),
) -> AdminUsersService:
    return AdminUsersService(sessions=sessions, users=users, audit=audit, config=config)


@lru_cache
def get_file_encryption_service() -> FileEncryptionService:
    return FileEncryptionService(get_config().security.file_encryption_key)


async def get_current_user(
    request: Request,
    sessions: SessionRepository = Depends(get_sessions),
    config: Config = Depends(get_config),
    users: UserRepository = Depends(get_user_repository),
) -> UserORM:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        raise UnauthorizedError("Authentication required")

    payload = decode_access_token(token, config)
    user = await users.get_by_id(int(payload["sub"]))
    if (
        user is None
        or not user.is_active
        or user.force_password_change
        or not await sessions.active(user.id, payload.get("grant", ""))
    ):
        raise UnauthorizedError("Invalid user")
    return user


async def get_current_user_optional(
    request: Request,
    sessions: SessionRepository = Depends(get_sessions),
    config: Config = Depends(get_config),
    users: UserRepository = Depends(get_user_repository),
) -> UserORM | None:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        return None
    try:
        payload = decode_access_token(token, config)
    except UnauthorizedError:
        return None
    user = await users.get_by_id(int(payload["sub"]))
    if (
        user is None
        or not user.is_active
        or user.force_password_change
        or not await sessions.active(user.id, payload.get("grant", ""))
    ):
        return None
    return user


def require_roles(
    roles: list[UserRole],
) -> Callable[..., Awaitable[UserORM]]:
    async def _guard(
        request: Request, user: UserORM = Depends(get_current_user)
    ) -> UserORM:
        if user.role not in roles:
            await record_denial(
                "access_denied",
                ip=request.client.host if request.client else "unknown",
                user_id=user.id,
            )
            raise ForbiddenError("Insufficient permissions")
        return user

    return _guard
