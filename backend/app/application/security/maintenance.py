from backend.app.application.exceptions import NotFoundError
from backend.app.application.security.audit_service import AuditService
from backend.app.config import get_config
from backend.app.domain.models.user import UserRole
from backend.app.infrastructure.db.database import get_session_factory
from backend.app.infrastructure.repositories.audit_repository import AuditRepository
from backend.app.infrastructure.repositories.session_repository import SessionRepository
from backend.app.infrastructure.repositories.user_repository import UserRepository
from backend.app.security.passwords import hash_async, validate_password


async def prune() -> None:
    async with get_session_factory().begin() as db:
        await SessionRepository(db).prune(60 * get_config().security.login_window_min)


async def reset_admin(password: str) -> None:
    validate_password(password)
    async with get_session_factory().begin() as db:
        users = UserRepository(db)
        user = await users.get_by_username(
            get_config().security.bootstrap_admin_username.strip()
        )
        if user is None:
            raise NotFoundError("Bootstrap account missing")
        user.password_hash = await hash_async(password)
        user.is_active = True
        user.role = UserRole.ADMIN
        user.force_password_change = False
        await SessionRepository(db).revoke_all(user.id)
        await AuditService(AuditRepository(db)).log(
            user_id=user.id, action="admin_recovered"
        )
