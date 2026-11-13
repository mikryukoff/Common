---
paths:
  - "**/*.py"
---

# Python Standards

## Imports
- Use imports from repo root only: `backend.app.*`.
- Group imports in order: stdlib, third-party, local.
- Never use relative imports beyond one level.

## Logging
- Use `backend.app.shared.logging_config.get_logger()` only
  (`get_logger(__name__)` binds `module` into structured JSON).
- Never use `print` or `logging.basicConfig` in modules.
- **Sink policy:** writing to **stdout** or **stderr** may be synchronous.
  **File** and **network** sinks must not block the request/event loop: use
  `logging.handlers.QueueHandler` + `QueueListener` (stdlib), or loguru
  `logger.add(..., enqueue=True)` for custom sinks that perform disk or network I/O.
- Emit structured events via loguru; JSON comes from `serialize()`.
- Prefer message + key fields (`request_id` is injected from context).
- Mask secrets with `mask_sensitive_data` / header-cookie helpers —
  exact/suffix field names (`password`, `token`, `api_key`, `*_secret`),
  never bare substring `"key"`.
- Never log cookies, OAuth/refresh tokens, API keys, or credential file
  contents.
- `LOG_BODY_ENABLED` / `LOG_VERBOSE_HTTP` are debug-only (default false);
  do not enable in production casually.
- Expected 4xx `ApplicationError` (e.g. `not_found`): compact DEBUG/INFO —
  no body/headers/cookies extraction, no WARNING spam.
- Richer HTTP error context (body/headers) is for 5xx / unhandled /
  validation only, and only when those flags allow body content.

## Errors
- Subclass `ApplicationError` for all application errors.
- Base classes live in `shared/exceptions.py`; domain-specific errors in
  `application/exceptions.py`.
- Define `error_code`, `status_code`, `details` on each error.
- Never swallow exceptions with a bare `except:`.
- Never return a raw `dict` instead of `ErrorResponse`.

## Examples
```python
# Correct
from pathlib import Path

from backend.app.application.exceptions import ApplicationError
from backend.app.shared.logging_config import get_logger

logger = get_logger(__name__)

async def read_settings(path: Path) -> dict:
    logger.info("loading_config path={}", path)
    ...

# Wrong
import logging
print("loading")  # bare print
logger = logging.getLogger(__name__)  # basicConfig not allowed
```
