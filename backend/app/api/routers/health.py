from fastapi import APIRouter

from backend.app.api.schemas.health import HealthResponse, VersionResponse
from backend.app.application.health import check_ready
from backend.app.config import get_config

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness-проверка для Docker HEALTHCHECK."""

    return HealthResponse(status="ok")


@router.get("/version", response_model=VersionResponse)
async def version() -> VersionResponse:
    return VersionResponse(version=get_config().app.version)


@router.get("/ready", response_model=HealthResponse)
async def ready() -> HealthResponse:
    await check_ready()
    return HealthResponse(status="ready")
