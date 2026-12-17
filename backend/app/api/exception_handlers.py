from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as HTTPError

from backend.app.api.middleware.request_logging import debug_body
from backend.app.api.schemas.error_response import ErrorResponse
from backend.app.application.exceptions import ApplicationError
from backend.app.shared.logging_config import StructuredLogger, get_structured_logger


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "N/A")


def _bind_compact(
    slog: StructuredLogger,
    request: Request,
    *,
    status_code: int,
    exc: Exception,
) -> Any:
    """Minimal bind for expected client errors — no body/headers/cookies."""
    return slog.logger.bind(
        request_id=_request_id(request),
        method=request.method,
        path=request.url.path,
        status_code=status_code,
        error_type=type(exc).__name__,
        error_message=type(exc).__name__,
        error_code=getattr(exc, "error_code", "N/A"),
    )


async def _bind_verbose_error_context(
    slog: StructuredLogger,
    request: Request,
    *,
    status_code: int,
    exc: Exception,
) -> Any:
    """Richer context for 5xx / validation — may extract body when enabled."""
    return slog.logger.bind(
        request_id=_request_id(request),
        method=request.method,
        path=request.url.path,
        client_host=request.client.host if request.client else "unknown",
        headers=slog.mask_headers(dict(request.headers)),
        cookies=slog.mask_cookies(dict(request.cookies)),
        body=debug_body(request) if status_code != 422 else None,
        content_type=request.headers.get("content-type", "N/A"),
        status_code=status_code,
        error_type=type(exc).__name__,
        error_message=type(exc).__name__,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApplicationError)
    async def application_error_handler(
        request: Request, exc: ApplicationError
    ) -> JSONResponse:
        slog = get_structured_logger()
        if exc.status_code < 500:
            # Expected 4xx: compact DEBUG/INFO — no body/header extraction.
            bound_logger = _bind_compact(
                slog, request, status_code=exc.status_code, exc=exc
            )
            log_fn = bound_logger.debug if exc.status_code == 404 else bound_logger.info
            log_fn(
                "Application error. path={} error_code={} message={}",
                request.url.path,
                exc.error_code,
                exc.message,
            )
        else:
            bound_logger = await _bind_verbose_error_context(
                slog, request, status_code=exc.status_code, exc=exc
            )
            bound_logger.warning(
                "Application error. path={} error_code={} message={}",
                request.url.path,
                exc.error_code,
                exc.message,
            )
        payload = ErrorResponse(
            error=exc.error_code,
            status_code=exc.status_code,
            message=exc.message,
            details=exc.details,
            request_id=_request_id(request),
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def request_validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        slog = get_structured_logger()
        # Input, context and validator messages can all contain secrets.
        safe_errors = [
            {"loc": e["loc"], "type": e["type"], "msg": "Invalid value"}
            for e in exc.errors()
        ]
        bound_logger = await _bind_verbose_error_context(
            slog, request, status_code=422, exc=exc
        )
        bound_logger.warning(
            "Request validation failed. path={} errors={}",
            request.url.path,
            safe_errors,
        )
        payload = ErrorResponse(
            error="request_validation_error",
            message="Request validation failed",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            details={"errors": safe_errors},
            request_id=_request_id(request),
        )
        return JSONResponse(status_code=422, content=payload.model_dump())

    @app.exception_handler(HTTPError)
    async def http_error(request: Request, exc: HTTPError) -> JSONResponse:
        message = HTTPStatus(exc.status_code).phrase
        payload = ErrorResponse(
            error=message.lower().replace(" ", "_"),
            status_code=exc.status_code,
            message=message,
            request_id=_request_id(request),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        slog = get_structured_logger()
        bound_logger = await _bind_verbose_error_context(
            slog,
            request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            exc=exc,
        )
        bound_logger.error("Unhandled exception. path={}", request.url.path)
        payload = ErrorResponse(
            error="internal_server_error",
            message="Internal server error",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            request_id=_request_id(request),
        )
        return JSONResponse(
            status_code=500,
            content=payload.model_dump(),
            headers={"X-Request-ID": payload.request_id},
        )
