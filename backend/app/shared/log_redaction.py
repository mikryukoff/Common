"""Сокращение и маскирование значений в логах."""

from __future__ import annotations

import json
from typing import Any

_MASK = "***MASKED***"

# Exact field names (normalized: lower, '-' → '_').
_SENSITIVE_EXACT: frozenset[str] = frozenset(
    {
        "password",
        "passwd",
        "token",
        "secret",
        "key",
        "api_key",
        "access_token",
        "refresh_token",
        "client_secret",
        "authorization",
        "cookie",
        "cookies",
        "set_cookie",
        "x_api_key",
        "oauth",
        "oauth_token",
    }
)

# Suffix-safe patterns — never bare substring "key" (would hit "keyboard").
_SENSITIVE_SUFFIXES: tuple[str, ...] = (
    "_password",
    "_passwd",
    "_token",
    "_secret",
    "_api_key",
    "_key",
)


def truncate_str(value: str, max_len: int = 400) -> str:
    text = (value or "").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 20] + "… [truncated]"


def redact_value(value: Any, max_len: int = 400) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        return truncate_str(value, max_len)
    if isinstance(value, (int, float, bool)):
        return value
    try:
        raw = json.dumps(value, ensure_ascii=False)
    except TypeError:
        raw = str(value)
    return truncate_str(raw, max(200, max_len))


def normalize_field_name(name: str) -> str:
    return name.lower().replace("-", "_").strip()


def is_sensitive_field_name(name: str) -> bool:
    """Exact / suffix match for secret-like keys; not substring 'key'."""
    normalized = normalize_field_name(name)
    if not normalized:
        return False
    if normalized in _SENSITIVE_EXACT:
        return True
    return any(normalized.endswith(suffix) for suffix in _SENSITIVE_SUFFIXES)


def mask_sensitive_data(data: Any) -> Any:
    """Recursively mask sensitive dict keys; leave unrelated fields intact."""
    if isinstance(data, dict):
        masked: dict[Any, Any] = {}
        for key, value in data.items():
            if isinstance(key, str) and is_sensitive_field_name(key):
                masked[key] = _MASK
            else:
                masked[key] = mask_sensitive_data(value)
        return masked
    if isinstance(data, list):
        return [mask_sensitive_data(item) for item in data]
    return data
