from dataclasses import dataclass
from time import time
from uuid import uuid4

from backend.app.application.exceptions import (
    ForbiddenError,
    TooManyRequestsError,
    UnauthorizedError,
)
from backend.app.application.security.audit_service import AuditService, record_denial
from backend.app.config import Config
from backend.app.domain.models.user import User
from backend.app.infrastructure.db.database import get_session_factory
from backend.app.infrastructure.db.models.user import UserORM
from backend.app.infrastructure.repositories.session_repository import SessionRepository
from backend.app.infrastructure.repositories.user_repository import UserRepository
from backend.app.security.passwords import (
    generate_temporary_password,
    hash_async,
    validate_password,
    verify_async,
)
from backend.app.security.rate_limit import reserve_attempt
from backend.app.security.tokens import (
    create_access_token,
    create_change_password_token,
    create_refresh_token,
    decode_change_password_token,
    decode_refresh_token,
)


@dataclass(frozen=True, slots=True)
class AuthTokens:
    """Пара access/refresh токенов для установки cookies в api-слое."""

    access_token: str
    refresh_token: str


@dataclass(frozen=True, slots=True)
class ForcePasswordChange:
    """Логин успешен, но нужна смена временного пароля."""

    token: str


@dataclass(frozen=True, slots=True)
class LoginSuccess:
    """Успешный логин с токенами сессии."""

    user: User
    tokens: AuthTokens


class AuthService:
    """Оркестрация логина, refresh и смены пароля."""

    def __init__(
        self,
        *,
        users: UserRepository,
        sessions: SessionRepository,
        audit: AuditService,
        config: Config,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.audit = audit
        self.config = config

    def generate_password(self) -> str:
        if not self.config.security.allow_password_generator_endpoint:
            raise ForbiddenError("Password generator endpoint is disabled")
        return generate_temporary_password(self.config.security.temp_password_len)

    async def _issue_tokens(self, user: UserORM) -> AuthTokens:
        nonce = str(uuid4())
        await self.sessions.issue(
            user.id,
            nonce,
            int(time()) + 86400 * self.config.security.jwt_refresh_ttl_days,
        )
        return AuthTokens(
            create_access_token(
                user.id,
                user.role.value,
                self.config,
                username=user.username,
                grant=nonce,
            ),
            create_refresh_token(
                user.id,
                user.role.value,
                self.config,
                username=user.username,
                grant=nonce,
            ),
        )

    async def login(
        self, *, username: str, password: str, ip: str
    ) -> LoginSuccess | ForcePasswordChange:
        # Reserve before hashing. Failed requests roll back their main transaction.
        now = int(time())
        async with get_session_factory().begin() as db:
            window = await SessionRepository(db).lock_window(ip, now)
            allowed = reserve_attempt(window, self.config.security, now)
        if not allowed:
            await record_denial("login_blocked", ip=ip)
            raise TooManyRequestsError("Too many login attempts")
        user = await self.users.get_by_username(username)
        if user is None or not await verify_async(password, user.password_hash):
            await record_denial(
                "login_failed", ip=ip, user_id=user.id if user else None
            )
            raise UnauthorizedError("Invalid credentials")
        # Check for a concurrent password reset after the costly verification.
        original = user.password_hash
        user = await self.users.lock(user.id)
        if user is None or not user.is_active or user.password_hash != original:
            await record_denial("login_failed_inactive", ip=ip)
            raise UnauthorizedError("Invalid credentials")
        if original.startswith("pbkdf2_sha256$120000$"):
            user.password_hash = await hash_async(password)
        await self.sessions.clear_attempts(ip)
        if user.force_password_change:
            token = create_change_password_token(user.id, self.config)
            data = decode_change_password_token(token, self.config)
            await self.sessions.issue(user.id, data["jti"], data["exp"])
            await self.audit.log(
                user_id=user.id,
                action="login_force_password_change",
                details={"ip": ip},
            )
            return ForcePasswordChange(token)
        tokens = await self._issue_tokens(user)
        await self.audit.log(
            user_id=user.id, action="login_success", details={"ip": ip}
        )
        return LoginSuccess(
            User(
                id=user.id,
                username=user.username,
                role=user.role,
                is_active=user.is_active,
                force_password_change=user.force_password_change,
            ),
            tokens,
        )

    async def refresh(self, *, refresh_token: str) -> AuthTokens:
        data = decode_refresh_token(refresh_token, self.config)
        user = await self.users.lock(int(data["sub"]))
        if (
            user is None
            or not user.is_active
            or user.force_password_change
            or not await self.sessions.consume(user.id, data.get("grant", ""))
        ):
            raise UnauthorizedError("Invalid session")
        return await self._issue_tokens(user)

    async def logout(self, token: str | None) -> None:
        if not token:
            return
        try:
            data = decode_refresh_token(token, self.config)
        except UnauthorizedError:
            return
        await self.sessions.consume(int(data["sub"]), data.get("grant", ""))

    async def change_password(
        self,
        *,
        new_password: str,
        current_password: str | None,
        change_password_token: str | None,
        current_user: UserORM | None,
    ) -> bool:
        validate_password(new_password)
        if change_password_token:
            data = decode_change_password_token(change_password_token, self.config)
            user = await self.users.lock(int(data["sub"]))
            if (
                user is None
                or not user.is_active
                or not user.force_password_change
                or not await self.sessions.consume(user.id, data["jti"])
            ):
                raise UnauthorizedError("Invalid password change token")
        else:
            if current_user is None or not current_password:
                raise UnauthorizedError("Authentication required")
            user = await self.users.lock(current_user.id)
            if (
                user is None
                or not user.is_active
                or not await verify_async(current_password, user.password_hash)
            ):
                raise UnauthorizedError("Current password is invalid")
        user.password_hash = await hash_async(new_password)
        user.force_password_change = False
        await self.sessions.revoke_all(user.id)
        await self.users.flush()
        await self.audit.log(user_id=user.id, action="password_changed")
        return True
