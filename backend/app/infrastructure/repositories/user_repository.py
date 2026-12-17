from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.infrastructure.db.models.user import UserORM


class DuplicateUsername(Exception):
    pass


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_username(self, username: str) -> UserORM | None:
        result = await self._session.execute(
            select(UserORM).where(UserORM.username == username)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> UserORM | None:
        return await self._session.get(UserORM, user_id)

    async def list_users(self, *, offset: int = 0, limit: int = 50) -> list[UserORM]:
        result = await self._session.execute(
            select(UserORM).order_by(UserORM.id.asc()).offset(offset).limit(limit)
        )
        return list(result.scalars())

    async def add(self, user: UserORM) -> UserORM:
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            if exc.orig and exc.orig.args[0] == 1062:
                raise DuplicateUsername from exc
            raise
        return user

    async def flush(self) -> None:
        """Сохраняет изменения уже загруженных сущностей в текущей транзакции."""

        await self._session.flush()

    async def lock(self, user_id: int) -> UserORM | None:
        return await self._session.get(
            UserORM, user_id, with_for_update=True, populate_existing=True
        )
