import pytest

from backend.app.config.config import load_config


def test_load_config_blocks_insecure_defaults_in_production(
    monkeypatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("JWT_ACCESS_SECRET", raising=False)
    monkeypatch.delenv("JWT_REFRESH_SECRET", raising=False)
    monkeypatch.delenv("JWT_CHANGE_PASSWORD_SECRET", raising=False)
    monkeypatch.delenv("FILE_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("BOOTSTRAP_ADMIN_RESET_PASSWORD_ON_START", "false")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    monkeypatch.setenv("AUTH_COOKIE_SAMESITE", "strict")

    try:
        load_config("")
    except ValueError as exc:
        assert "insecure default secrets" in str(exc).lower()
    else:
        raise AssertionError("Expected production config validation error")


def test_load_config_accepts_secure_values_in_production(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv(
        "JWT_ACCESS_SECRET", "prod-access-secret-unique-for-test-only-2026"
    )
    monkeypatch.setenv(
        "JWT_REFRESH_SECRET", "prod-refresh-secret-unique-for-test-only-2026"
    )
    monkeypatch.setenv(
        "JWT_CHANGE_PASSWORD_SECRET", "prod-change-secret-unique-for-test-only-2026"
    )
    monkeypatch.setenv("FILE_ENCRYPTION_KEY", "prod-file-encryption-secret-for-test")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "ProdAdminStrong#2048")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_RESET_PASSWORD_ON_START", "false")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    monkeypatch.setenv("AUTH_COOKIE_SAMESITE", "strict")

    cfg = load_config("")
    assert cfg.app.environment == "production"
    assert cfg.security.auth_cookie_secure is True


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("JWT_REFRESH_SECRET", ""),
        ("JWT_ACCESS_SECRET", " " * 40),
        ("JWT_ACCESS_SECRET", "short"),
        ("JWT_ACCESS_SECRET", "a" * 40),
        ("DB_PORT", "65536"),
        ("JWT_ACCESS_TTL_MIN", "0"),
        ("LOGIN_ATTEMPTS_LIMIT", "-1"),
        ("LOG_VERBOSE_HTTP", "true"),
        ("LOG_BODY_ENABLED", "true"),
        ("AUTH_COOKIE_SECURE", "false"),
        ("ENVIRONMENT", "produciton"),
        ("BOOTSTRAP_ADMIN_RESET_PASSWORD_ON_START", "true"),
    ],
)
def test_production_rejects_invalid(
    monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    load_config("")
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError):
        load_config("")


def test_duplicate_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "true")
    monkeypatch.setenv("JWT_REFRESH_SECRET", load_config("").security.jwt_access_secret)
    with pytest.raises(ValueError, match="distinct"):
        load_config("")
