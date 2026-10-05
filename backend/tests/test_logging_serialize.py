"""Tests for structured serialize helpers (module field, config flags)."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

from backend.app.shared.logging_config import get_structured_logger


def test_serialize_includes_module_when_bound() -> None:
    slog = get_structured_logger()
    record = {
        "message": "hello",
        "time": datetime(2026, 1, 1, 12, 0, 0),
        "level": SimpleNamespace(name="INFO"),
        "extra": {
            "request_id": "r1",
            "user_log_key": "unauthenticated",
            "module": "backend.app.demo",
            "method": "N/A",
            "path": "N/A",
            "status_code": "N/A",
            "duration_ms": "N/A",
            "error_type": "N/A",
            "error_message": "N/A",
        },
    }
    line = slog.serialize(record)
    assert '"module": "backend.app.demo"' in line
    assert '"message": "hello"' in line


def test_logger_flags_come_from_config() -> None:
    slog = get_structured_logger()
    assert slog.log_body_enabled is bool(slog.config.logger.log_body_enabled)
    assert slog.log_verbose_http is bool(slog.config.logger.log_verbose_http)
