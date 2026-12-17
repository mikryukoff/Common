import asyncio

from sqlalchemy.exc import SQLAlchemyError

from backend.app.infrastructure.repositories.health_repository import probe
from backend.app.shared.exceptions import ApplicationError


class Unavailable(ApplicationError):
    status_code = 503
    error_code = "unavailable"


async def check_ready() -> None:
    try:
        async with asyncio.timeout(3):
            await probe()
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        raise Unavailable("Database unavailable") from exc
