from __future__ import annotations

from backend.app.config import get_config
from backend.app.domain.models.user import UserRole
from backend.app.infrastructure.db.database import get_session_factory
from backend.app.infrastructure.db.models.user import UserORM
from backend.app.infrastructure.repositories.user_repository import (
    DuplicateUsername,
    UserRepository,
)
from backend.app.security.passwords import hash_async
from backend.app.shared.logging_config import get_logger


async def ensure_admin_user_from_env() -> None:
    """Создаёт один раз bootstrap-админа из переменных окружения."""

    cfg = get_config()
    sec = cfg.security
    if not sec.bootstrap_enabled:
        return
    name = sec.bootstrap_admin_username.strip()
    if not name or not sec.bootstrap_admin_password:
        raise ValueError("Missing bootstrap credentials")
    factory = get_session_factory()
    try:
        async with factory.begin() as session:
            users = UserRepository(session)
            if await users.get_by_username(name) is not None:
                return
            await users.add(
                UserORM(
                    username=name,
                    role=UserRole(sec.bootstrap_admin_role),
                    password_hash=await hash_async(sec.bootstrap_admin_password),
                    force_password_change=False,
                    is_active=sec.bootstrap_admin_is_active,
                )
            )
    except DuplicateUsername:
        # Concurrent bootstrap committed first. Do not rewrite its credentials.
        async with factory() as session:
            if await UserRepository(session).get_by_username(name) is None:
                raise
        get_logger(__name__).info("Bootstrap already completed")
