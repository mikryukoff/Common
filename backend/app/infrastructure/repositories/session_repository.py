from time import time

from sqlalchemy import delete, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.infrastructure.db.models.auth import GrantORM, LoginWindowORM


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def issue(self, uid: int, nonce: str, expires: int) -> None:
        self.db.add(GrantORM(user_id=uid, nonce=nonce, expires=expires))
        await self.db.flush()

    async def active(self, uid: int, nonce: str) -> bool:
        stmt = select(GrantORM.id).where(
            GrantORM.user_id == uid,
            GrantORM.nonce == nonce,
            GrantORM.expires > int(time()),
        )
        return await self.db.scalar(stmt) is not None

    async def consume(self, uid: int, nonce: str) -> bool:
        # One DELETE wins even when different workers receive the same token.
        result = await self.db.execute(
            delete(GrantORM).where(
                GrantORM.user_id == uid,
                GrantORM.nonce == nonce,
                GrantORM.expires > int(time()),
            )
        )

        assert isinstance(result, CursorResult)
        return result.rowcount == 1

    async def revoke_all(self, uid: int) -> None:
        await self.db.execute(delete(GrantORM).where(GrantORM.user_id == uid))

    async def clear_attempts(self, ip: str) -> None:
        await self.db.execute(delete(LoginWindowORM).where(LoginWindowORM.ip == ip))

    async def lock_window(self, ip: str, now: int) -> LoginWindowORM:
        # MySQL serializes first writers using the unique IP index.
        stmt = insert(LoginWindowORM).values(
            ip=ip, attempts=0, started=now, blocked_until=0
        )
        await self.db.execute(stmt.on_duplicate_key_update(ip=ip))
        result = await self.db.execute(
            select(LoginWindowORM).where(LoginWindowORM.ip == ip).with_for_update()
        )
        return result.scalar_one()

    async def prune(self, window_seconds: int) -> None:
        now = int(time())
        await self.db.execute(delete(GrantORM).where(GrantORM.expires <= now))
        await self.db.execute(
            delete(LoginWindowORM).where(
                LoginWindowORM.blocked_until <= now,
                LoginWindowORM.started <= now - window_seconds,
            )
        )
