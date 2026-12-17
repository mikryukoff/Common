from sqlalchemy import select

from backend.app.infrastructure.db.database import get_session_factory
from backend.app.infrastructure.db.models.auth import GrantORM


async def probe() -> None:
    async with get_session_factory()() as session:
        await session.execute(select(GrantORM.id).limit(1))
