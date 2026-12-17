from __future__ import annotations

import json
import sys
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, Any

from loguru import logger

from backend.app.config import get_config
from backend.app.shared.log_redaction import mask_sensitive_data, truncate_str
from backend.app.shared.request_log_context import user_log_key_var

if TYPE_CHECKING:
    from loguru import Logger


class StructuredLogger:
    def __init__(self) -> None:
        self.config = get_config()
        self.logger = logger
        self.logs_path = Path(self.config.logger.logs_path)
        self._is_configured = False
        self.request_id_ctx: ContextVar[str] = ContextVar("request_id", default="N/A")
        self.log_body_enabled = bool(self.config.logger.log_body_enabled)
        self.log_verbose_http = bool(self.config.logger.log_verbose_http)

    def _append_user_app_line(self, message) -> None:
        rec = message.record
        extra = rec["extra"]
        line = extra.get("serialized")
        if not line:
            return
        key = extra.get("user_log_key", "unauthenticated")
        day = rec["time"].strftime("%Y-%m-%d")
        safe_key = (
            "".join(c if c.isalnum() or c in "._-" else "_" for c in key)[:80]
            or "unauthenticated"
        )
        base = Path(self.config.user_data.base_path) / "users" / safe_key / "logs"
        base.mkdir(parents=True, exist_ok=True)
        fp = base / f"app_{day}.jsonl"
        with fp.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def setup_logger(self) -> None:
        if self._is_configured:
            return

        self.logger.remove()
        self.logger.configure(patcher=self.patching)
        self.logs_path.mkdir(parents=True, exist_ok=True)

        self.logger.add(
            sys.stdout,
            format="{extra[serialized]}",
            level="INFO",
            colorize=True,
            backtrace=False,
            diagnose=False,
        )
        self.logger.add(
            self._append_user_app_line,
            level="DEBUG",
            backtrace=False,
            diagnose=False,
            enqueue=True,
        )

        def security_sink(message) -> None:
            rec = message.record
            line = rec["extra"].get("serialized")
            if line:
                day = rec["time"].strftime("%Y-%m-%d")
                path = self.logs_path / f"security_audit_{day}.jsonl"
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")

        self.logger.add(
            security_sink,
            level="INFO",
            backtrace=False,
            diagnose=False,
            enqueue=True,
            filter=lambda record: record.get("message") == "Security audit event",
        )
        self._is_configured = True

    def serialize(self, record) -> str:
        status_code = record["extra"].get("status_code", "N/A")
        message = record.get("message", "")
        is_request_handled = message == "Request handled"
        is_success_status = isinstance(status_code, int) and status_code < 400
        compact_http = is_request_handled and is_success_status

        log_data: dict[str, Any] = {
            "message": message,
            "timestamp": record["time"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "level": record["level"].name,
            "request_id": record["extra"].get("request_id", "N/A"),
            "user_log_key": record["extra"].get("user_log_key", "unauthenticated"),
            "method": record["extra"].get("method", "N/A"),
            "path": record["extra"].get("path", "N/A"),
            "status_code": record["extra"].get("status_code", "N/A"),
            "duration_ms": record["extra"].get("duration_ms", "N/A"),
            "error_type": record["extra"].get("error_type", "N/A"),
            "error_message": record["extra"].get("error_message", "N/A"),
        }

        module = record["extra"].get("module")
        if module:
            log_data["module"] = module

        if message == "Security audit event":
            log_data["audit_user_id"] = record["extra"].get("user_id", "N/A")
            log_data["action"] = record["extra"].get("action", "N/A")
            log_data["details"] = record["extra"].get("details", {})

        if compact_http:
            pass
        elif self.log_verbose_http:
            log_data["headers"] = record["extra"].get("headers", {})
            log_data["cookies"] = record["extra"].get("cookies", {})
            log_data["body"] = record["extra"].get("body", "N/A")
            log_data["content_type"] = record["extra"].get("content_type", "N/A")
        elif message == "Request failed":
            log_data["error_message"] = truncate_str(
                str(record["extra"].get("error_message", "")), 500
            )

        return json.dumps(log_data, ensure_ascii=False)

    def patching(self, record) -> None:
        if "request_id" not in record["extra"]:
            record["extra"]["request_id"] = self.request_id_ctx.get()
        record["extra"]["user_log_key"] = user_log_key_var.get()
        record["extra"]["serialized"] = self.serialize(record)

    def set_request_id(self, request_id: str):
        return self.request_id_ctx.set(request_id)

    def reset_request_id(self, token) -> None:
        self.request_id_ctx.reset(token)

    def bind_request(self, request_id: str):
        return self.logger.bind(request_id=request_id)

    def mask_headers(self, headers: dict[str, str]) -> dict[str, str]:
        sensitive = {"authorization", "cookie", "set-cookie", "x-api-key"}
        masked: dict[str, str] = {}
        for key, value in headers.items():
            if any(item in key.lower() for item in sensitive):
                masked[key] = "***MASKED***"
            else:
                masked[key] = value
        return masked

    def mask_cookies(self, cookies: dict[str, str]) -> dict[str, str]:
        # Never log cookie values (auth/session or third-party credentials).
        return {key: "***MASKED***" for key in cookies}

    def mask_sensitive_data(self, data: Any) -> Any:
        return mask_sensitive_data(data)


_structured_logger: StructuredLogger | None = None


def get_structured_logger() -> StructuredLogger:
    global _structured_logger
    if _structured_logger is None:
        _structured_logger = StructuredLogger()
    return _structured_logger


def get_logger(name: str | None = None) -> Logger:
    """Единая точка логирования. `name` — обычно `__name__` модуля."""

    log = get_structured_logger().logger
    if name is None:
        return log
    return log.bind(module=name)


def setup_logger() -> None:
    """Настраивает sinks структурированного логгера."""

    get_structured_logger().setup_logger()
