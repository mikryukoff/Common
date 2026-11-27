---
paths:
  - "**/*.py"
---

# Python Standards

## Imports

- Use absolute imports from repo root: `backend.app.*`.
- Relative imports (`from .x import Y`) are allowed only for re-exports in a
  package's `__init__.py`; never use `..`.
- Group imports in order: stdlib, third-party, local.

## Logging

- Use `backend.app.shared.logging_config.get_logger()` only
  (`get_logger(__name__)` binds `module` into structured JSON).
- The logging stack is loguru. Never use `print`, `logging.getLogger` or
  `logging.basicConfig` in modules; stdlib `logging.handlers` is allowed only
  for sink plumbing (see sink policy).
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
- After `rollback` + logging in `except Exception`, re-raise (`raise`);
  do not continue as if the operation succeeded. Best-effort swallowing is
  allowed only for non-critical paths (e.g. log enrichment), with a comment.
- Never return a raw `dict` instead of `ErrorResponse`.

## Examples

```python
# Correct
from pathlib import Path

from backend.app.shared.exceptions import NotFoundError
from backend.app.shared.logging_config import get_logger

logger = get_logger(__name__)

async def read_settings(path: Path) -> dict[str, str]:
    logger.info("loading_config path={}", path)
    if not path.exists():
        raise NotFoundError("settings file not found")
    ...

# Wrong
import logging
print("loading")  # bare print
logger = logging.getLogger(__name__)  # basicConfig not allowed
```
