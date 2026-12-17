from types import SimpleNamespace

from backend.app.config import get_config
from backend.app.security.rate_limit import reserve_attempt


def test_block_expires_and_resets_counter() -> None:
    window = SimpleNamespace(started=100, attempts=0, blocked_until=0)
    sec = get_config().security
    for _ in range(sec.login_attempts_limit):
        assert reserve_attempt(window, sec, 100)
    assert not reserve_attempt(window, sec, 101)
    assert reserve_attempt(window, sec, window.blocked_until)
    assert window.attempts == 1
