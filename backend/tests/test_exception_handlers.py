import asyncio
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from backend.app.api.exception_handlers import register_exception_handlers
from backend.app.application.exceptions import (
    ApplicationError,
    ConflictError,
    NotFoundError,
    UnauthorizedError,
    UserNotFoundError,
    ValidationError,
)
from backend.app.shared import logging_config as logging_config_mod


def _make_request(app: FastAPI, request_id: str = "RID-TEST") -> Request:
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/test",
        "raw_path": b"/test",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "app": app,
    }
    request = Request(scope, receive)
    request.state.request_id = request_id
    return request


def test_application_error_handler_payload() -> None:
    app = FastAPI()
    register_exception_handlers(app)
    handler = app.exception_handlers[ApplicationError]
    request = _make_request(app, request_id="RID-123")

    cases = [
        (ApplicationError("base", details={"x": 1}), 400, "application_error"),
        (NotFoundError("missing"), 404, "not_found"),
        (ConflictError("dup"), 409, "conflict"),
        (ValidationError("bad"), 422, "validation_error"),
        (UnauthorizedError("nope"), 401, "unauthorized"),
        (UserNotFoundError(9), 404, "user_not_found"),
    ]

    for exc, status_code, error_code in cases:
        response = asyncio.run(handler(request, exc))
        payload = response.body.decode("utf-8")
        assert response.status_code == status_code
        assert f'"error":"{error_code}"' in payload
        assert '"request_id":"RID-123"' in payload


def test_request_validation_handler() -> None:
    app = FastAPI()
    register_exception_handlers(app)
    handler = app.exception_handlers[RequestValidationError]
    request = _make_request(app, request_id="RID-VAL")
    exc = RequestValidationError(
        errors=[{"loc": ["query", "value"], "msg": "invalid", "type": "value_error"}]
    )
    response = asyncio.run(handler(request, exc))
    payload = response.body.decode("utf-8")
    assert response.status_code == 422
    assert '"error":"request_validation_error"' in payload


def test_unhandled_exception_handler() -> None:
    app = FastAPI()
    register_exception_handlers(app)
    handler = app.exception_handlers[Exception]
    request = _make_request(app, request_id="RID-500")
    response = asyncio.run(handler(request, RuntimeError("boom")))
    payload = response.body.decode("utf-8")
    assert response.status_code == 500
    assert '"error":"internal_server_error"' in payload
    assert '"request_id":"RID-500"' in payload


def test_not_found_skips_body_extract(monkeypatch) -> None:
    app = FastAPI()
    register_exception_handlers(app)
    handler = app.exception_handlers[ApplicationError]
    request = _make_request(app, request_id="RID-404")

    slog = MagicMock()
    slog.logger = MagicMock()
    bound = MagicMock()
    slog.logger.bind.return_value = bound
    bound.debug = MagicMock()
    bound.info = MagicMock()
    slog.safe_extract_body = AsyncMock(return_value="should-not-run")
    slog.mask_headers = MagicMock(return_value={})
    slog.mask_cookies = MagicMock(return_value={})
    monkeypatch.setattr(logging_config_mod, "_structured_logger", slog)
    monkeypatch.setattr(
        "backend.app.api.exception_handlers.get_structured_logger",
        lambda: slog,
    )

    response = asyncio.run(handler(request, NotFoundError("missing")))
    assert response.status_code == 404
    slog.safe_extract_body.assert_not_awaited()
    slog.mask_headers.assert_not_called()
    slog.mask_cookies.assert_not_called()
    bound.debug.assert_called_once()
    bound.info.assert_not_called()


def test_application_error_4xx_info_skips_body(monkeypatch) -> None:
    app = FastAPI()
    register_exception_handlers(app)
    handler = app.exception_handlers[ApplicationError]
    request = _make_request(app, request_id="RID-400")

    slog = MagicMock()
    slog.logger = MagicMock()
    bound = MagicMock()
    slog.logger.bind.return_value = bound
    bound.debug = MagicMock()
    bound.info = MagicMock()
    slog.safe_extract_body = AsyncMock()
    monkeypatch.setattr(
        "backend.app.api.exception_handlers.get_structured_logger",
        lambda: slog,
    )

    response = asyncio.run(handler(request, ApplicationError("base")))
    assert response.status_code == 400
    slog.safe_extract_body.assert_not_awaited()
    bound.info.assert_called_once()
    bound.debug.assert_not_called()
