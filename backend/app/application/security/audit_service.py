from __future__ import annotations

from backend.app.infrastructure.repositories.audit_repository import AuditRepository
from backend.app.shared.logging_config import get_logger


class AuditService:
    """Пишет аудит в БД и в security-лог."""

    def __init__(self, repo: AuditRepository) -> None:
        self.repo = repo

    async def log(
        self,
        *,
        user_id: int | None,
        action: str,
        details: dict | None = None,
    ) -> None:
        safe_details = details or {}
        await self.repo.create(user_id=user_id, action=action, details=safe_details)
        get_logger().bind(user_id=user_id, action=action, details=safe_details).info(
            "Security audit event"
        )


async def record_denial(action: str, *, ip: str, user_id: int | None = None) -> None:
    """A rejected request rolls back its own session. Keep this audit separate."""
    from backend.app.infrastructure.db.database import get_session_factory

    try:
        async with get_session_factory().begin() as session:
            await AuditService(AuditRepository(session)).log(
                user_id=user_id, action=action, details={"ip": ip}
            )
    except Exception as exc:
        # Best effort on denial: fail closed even when the audit store is offline.
        get_logger(__name__).error("Denial audit failed: {}", type(exc).__name__)
