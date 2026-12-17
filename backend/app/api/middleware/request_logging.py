from __future__ import annotations

import json
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request
from starlette.responses import Response

from backend.app.config import Config
from backend.app.security.tokens import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    decode_access_token,
    decode_refresh_token,
)
from backend.app.shared.log_redaction import mask_sensitive_data
from backend.app.shared.logging_config import get_structured_logger
from backend.app.shared.request_log_context import user_log_key_var
from backend.app.shared.user_log_key import format_user_log_key


def _user_log_key_from_request(request: Request, cfg: Config) -> str:
    def _format_from_payload(payload: dict[str, Any]) -> str:
        uid = int(payload["sub"])
        uname = payload.get("username")
        if isinstance(uname, str) and uname.strip():
            return format_user_log_key(user_id=uid, username=uname)
        return format_user_log_key(user_id=uid, username=None)

    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if token:
        try:
            payload = decode_access_token(token, cfg)
            return _format_from_payload(payload)
        except Exception:
            # Enrichment must not reject requests with stale cookies.
            return "unauthenticated"

    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if refresh_token:
        try:
            payload = decode_refresh_token(refresh_token, cfg)
            return _format_from_payload(payload)
        except Exception:
            # Enrichment must not reject requests with stale cookies.
            return "unauthenticated"

    return "unauthenticated"


async def request_logging(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    slog = get_structured_logger()
    rid = request.headers.get("X-Request-ID", "")
    if not rid or len(rid) > 100 or not rid.isascii() or not rid.isprintable():
        rid = str(uuid.uuid4())
    request.state.request_id = rid
    user = user_log_key_var.set(_user_log_key_from_request(request, slog.config))
    token = slog.set_request_id(rid)
    started = time.perf_counter()
    try:
        if slog.log_body_enabled and request.headers.get("content-type", "").startswith(
            "application/json"
        ):
            size = request.headers.get("content-length", "")
            if size.isdigit() and len(size) < 6 and int(size) <= 2048:
                request.state.debug_body = await request.body()
        response = await call_next(request)
        slog.bind_request(rid).bind(
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        ).info("Request handled")
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        slog.reset_request_id(token)
        user_log_key_var.reset(user)


def debug_body(request: Request) -> Any:
    body = getattr(request.state, "debug_body", None)
    if body and not request.url.path.startswith(("/auth", "/admin")):
        try:
            return mask_sensitive_data(json.loads(body))
        except (ValueError, UnicodeError):
            return "Invalid JSON"
    return "Body omitted"
