from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import secrets
import string
from functools import lru_cache


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return (
        "pbkdf2_sha256$600000$"
        + base64.b64encode(salt).decode("ascii")
        + "$"
        + base64.b64encode(digest).decode("ascii")
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algo, rounds_str, salt_b64, hash_b64 = password_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        rounds = int(rounds_str)
        if not 1 <= rounds <= 2_000_000:
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(hash_b64.encode("ascii"))
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(actual, expected)


def generate_temporary_password(length: int = 12) -> str:
    if length < 12:
        length = 12
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in candidate)
            and any(c.isupper() for c in candidate)
            and any(c.isdigit() for c in candidate)
            and any(c in "!@#$%^&*()-_=+" for c in candidate)
        ):
            return candidate


def validate_password(value: str) -> None:
    if not 8 <= len(value) <= 255:
        raise ValueError("Invalid password length")
    if not any(ch.islower() for ch in value):
        raise ValueError("Пароль должен содержать хотя бы одну строчную букву")
    if not any(ch.isupper() for ch in value):
        raise ValueError("Пароль должен содержать хотя бы одну заглавную букву")
    if not any(ch.isdigit() for ch in value):
        raise ValueError("Пароль должен содержать хотя бы одну цифру")
    if not any(ch in "!@#$%^&*()-_=+[]{};:,.<>?/\\|" for ch in value):
        raise ValueError("Пароль должен содержать хотя бы один спецсимвол")


@lru_cache
def _slots(loop: asyncio.AbstractEventLoop) -> asyncio.Semaphore:
    return asyncio.Semaphore(4)


async def hash_async(password: str) -> str:
    async with _slots(asyncio.get_running_loop()):
        return await asyncio.to_thread(hash_password, password)


async def verify_async(password: str, encoded: str) -> bool:
    async with _slots(asyncio.get_running_loop()):
        return await asyncio.to_thread(verify_password, password, encoded)
