from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.exception_handlers import register_exception_handlers
from backend.app.api.middleware.cache_control import register_cache_control
from backend.app.api.middleware.request_logging import request_logging
from backend.app.api.routers.admin import router as admin_router
from backend.app.api.routers.auth import router as auth_router
from backend.app.api.routers.health import router as health_router
from backend.app.api.schemas.error_response import ErrorResponse
from backend.app.application.health import check_ready
from backend.app.application.security.bootstrap_admin import ensure_admin_user_from_env
from backend.app.config import get_config
from backend.app.infrastructure.db.database import close_database
from backend.app.shared.logging_config import (
    get_logger,
    setup_logger,
)

BASE_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logger()
    log = get_logger()
    try:
        await check_ready()
        await ensure_admin_user_from_env()
        log.info("App startup completed")
        yield
    finally:
        await close_database()
        log.info("App shutdown")


def create_app() -> FastAPI:
    config = get_config()
    application = FastAPI(
        title=config.app.project_name,
        version=config.app.version,
        lifespan=lifespan,
        responses={
            code: {"model": ErrorResponse}
            for code in (400, 401, 403, 404, 409, 422, 429, 500, 503)
        },
    )

    register_cache_control(application)
    application.middleware("http")(request_logging)

    register_exception_handlers(application)
    application.include_router(health_router)

    application.include_router(auth_router)
    application.include_router(admin_router)

    @application.get("/favicon.svg")
    async def favicon_svg() -> FileResponse:
        path = FRONTEND_DIR / "favicon.svg"
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(
            path,
            media_type="image/svg+xml",
            headers={"Cache-Control": "no-store"},
        )

    if FRONTEND_DIR.is_dir():
        application.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")
        application.mount(
            "/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css"
        )
        application.mount(
            "/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend"
        )
    return application


app = create_app()
