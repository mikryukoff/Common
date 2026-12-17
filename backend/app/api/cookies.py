from typing import Literal, cast

from fastapi import Response

from backend.app.config import Config
from backend.app.security.tokens import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    cfg: Config,
) -> None:
    secure = bool(cfg.security.auth_cookie_secure)
    samesite = str(cfg.security.auth_cookie_samesite).lower()
    if samesite not in {"lax", "strict", "none"}:
        samesite = "strict"

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite=cast(Literal["strict", "none", "lax"], samesite),
        path="/",
        max_age=cfg.security.jwt_access_ttl_min * 60,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=cast(Literal["strict", "none", "lax"], samesite),
        path="/",
        max_age=cfg.security.jwt_refresh_ttl_days * 24 * 60 * 60,
    )


def clear_auth_cookies(response: Response, cfg: Config | None = None) -> None:
    secure = bool(cfg.security.auth_cookie_secure) if cfg is not None else True
    samesite = (
        str(cfg.security.auth_cookie_samesite).lower() if cfg is not None else "strict"
    )
    if samesite not in {"lax", "strict", "none"}:
        samesite = "strict"
    response.delete_cookie(
        ACCESS_COOKIE_NAME,
        path="/",
        secure=secure,
        samesite=cast(Literal["strict", "none", "lax"], samesite),
    )
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path="/",
        secure=secure,
        samesite=cast(Literal["strict", "none", "lax"], samesite),
    )
