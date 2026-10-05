"""Unit tests for log field redaction."""

from __future__ import annotations

from backend.app.shared.log_redaction import (
    is_sensitive_field_name,
    mask_sensitive_data,
)
from backend.app.shared.logging_config import get_structured_logger


def test_keyboard_not_masked() -> None:
    assert is_sensitive_field_name("keyboard") is False
    data = {"keyboard": "qwerty", "layout": "us"}
    assert mask_sensitive_data(data) == {"keyboard": "qwerty", "layout": "us"}


def test_password_and_api_key_masked() -> None:
    data = {
        "password": "secret",
        "api_key": "abc",
        "service_api_key": "xyz",
        "client_secret": "s",
        "title": "ok",
    }
    masked = mask_sensitive_data(data)
    assert masked["password"] == "***MASKED***"
    assert masked["api_key"] == "***MASKED***"
    assert masked["service_api_key"] == "***MASKED***"
    assert masked["client_secret"] == "***MASKED***"
    assert masked["title"] == "ok"


def test_nested_token_masked() -> None:
    data = {"user": {"access_token": "t", "name": "a"}}
    masked = mask_sensitive_data(data)
    assert masked["user"]["access_token"] == "***MASKED***"
    assert masked["user"]["name"] == "a"


def test_structured_logger_delegates_mask() -> None:
    slog = get_structured_logger()
    assert slog.mask_sensitive_data({"token": "x", "keyboard": "y"}) == {
        "token": "***MASKED***",
        "keyboard": "y",
    }
