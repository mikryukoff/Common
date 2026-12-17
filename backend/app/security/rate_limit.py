from typing import Protocol

from backend.app.config.config import Security


class Window(Protocol):
    started: int
    attempts: int
    blocked_until: int


def reserve_attempt(window: Window, security: Security, now: int) -> bool:
    """Apply a fixed window while the caller holds the row lock."""
    if window.blocked_until > now:
        return False
    if window.blocked_until or now - window.started >= 60 * security.login_window_min:
        window.started = now
        window.attempts = window.blocked_until = 0
    window.attempts += 1
    if window.attempts >= security.login_attempts_limit:
        window.blocked_until = now + 60 * security.login_block_min
    return True
