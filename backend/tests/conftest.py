"""Tests never inherit the developer database or load local .env files."""

import os
import secrets

from environs import Env

Env.read_env = lambda *args, **kwargs: None
os.environ.update(
    ENVIRONMENT="test",
    AUTH_RUNTIME_ID="",
    JWT_ACCESS_SECRET=secrets.token_hex(32),
    JWT_REFRESH_SECRET=secrets.token_hex(32),
    JWT_CHANGE_PASSWORD_SECRET=secrets.token_hex(32),
    FILE_ENCRYPTION_KEY=secrets.token_hex(32),
    DB_HOST="127.0.0.1",
    DB_PORT=os.getenv("COMMON_TEST_PORT", "33617"),
    DB_NAME="common_test",
    DB_USER="common_test",
    DB_PASSWORD=os.getenv("COMMON_TEST_PASSWORD") or secrets.token_hex(16),
    AUTH_COOKIE_SECURE="false",
    AUTH_COOKIE_SAMESITE="lax",
    BOOTSTRAP_ENABLED="true",
    BOOTSTRAP_ADMIN_USERNAME="test_admin",
    BOOTSTRAP_ADMIN_PASSWORD=secrets.token_urlsafe(24) + "#1Ab",
    BOOTSTRAP_ADMIN_ROLE="admin",
    BOOTSTRAP_ADMIN_IS_ACTIVE="true",
    BOOTSTRAP_ADMIN_RESET_PASSWORD_ON_START="false",
    LOGIN_ATTEMPTS_LIMIT="5",
    ALLOW_PASSWORD_GENERATOR_ENDPOINT="true",
    FORCE_RELOGIN_ON_RESTART="false",
    LOG_BODY_ENABLED="false",
    LOG_VERBOSE_HTTP="false",
)
