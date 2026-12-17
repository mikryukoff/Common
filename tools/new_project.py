"""Render a standalone service from an explicit list of public template files."""

import argparse
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = "backend/app/"
TEST = "backend/tests/"


def render(
    name: str,
    profile: str,
    *,
    auth: bool,
    backend_port: int,
    db_port: int,
    adminer_port: int,
    adminer: bool,
    jobs: bool,
    file_encryption: bool,
) -> dict[str, str]:
    web = profile == "web"
    db = profile != "minimal"
    if not db and (auth or adminer):
        raise ValueError("Auth and Adminer require MySQL")
    auth = auth or web
    adminer = adminer or web
    files = {}
    for key in (
        (ROOT / "tools/template_files.txt").read_text(encoding="utf8").splitlines()
    ):
        source = (ROOT / key).resolve()
        if not source.is_relative_to(ROOT) or source.name == ".env":
            raise ValueError(key)
        if not web and key.startswith("frontend/"):
            continue
        if not db and key.startswith(
            (
                "backend/alembic",
                APP + "infrastructure/db/",
                APP + "infrastructure/repositories/",
                "compose.test.yml",
                "tools/new_feature.py",
            )
        ):
            continue
        if not jobs and key.startswith(APP + "application/jobs/"):
            continue
        if (
            not auth
            and not key.endswith("/__init__.py")
            and key.startswith(
                (
                    APP + "api/cookies",
                    APP + "api/routers/auth",
                    APP + "api/routers/admin",
                    APP + "api/schemas/auth",
                    APP + "api/schemas/admin",
                    APP + "domain/models/user",
                    APP + "application/services/",
                    APP + "application/security/",
                    APP + "infrastructure/db/models/",
                    APP + "infrastructure/repositories/audit",
                    APP + "infrastructure/repositories/user",
                    APP + "infrastructure/repositories/session",
                    "backend/alembic/versions/",
                    "backend/scripts/manage.py",
                    TEST + "integration/",
                    TEST + "api/test_contract",
                    TEST + "api/test_failures",
                    TEST + "unit/test_auth",
                    TEST + "test_config_security",
                    TEST + "test_login_rate",
                    TEST + "test_security_core",
                    APP + "security/passwords",
                    APP + "security/tokens",
                    APP + "security/rate_limit",
                )
            )
        ):
            continue
        files[key] = source.read_text(encoding="utf8")
    if not auth:
        files.pop("tools/check_mysql.py", None)
        for module in ("domain/", "domain/models/", "infrastructure/db/models/"):
            path = APP + module + "__init__.py"
            if path in files:
                files[path] = ""
        files[APP + "api/dependencies.py"] = (
            ""
            if not db
            else """from typing import Annotated
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.infrastructure.db.database import get_async_session
DbSession=Annotated[AsyncSession, Depends(get_async_session,scope="function")]
"""
        )
        key = APP + "api/middleware/request_logging.py"
        src = files[key]
        src = (
            src[: src.index("from backend.app.security.tokens")]
            + src[src.index("from backend.app.shared.log_redaction") :]
        )
        files[key] = src[: src.index("def _user_log_key")] + src[
            src.index("async def request_logging") :
        ].replace(
            "_user_log_key_from_request(request, slog.config)", '"unauthenticated"'
        )
        if db:
            files[
                APP + "infrastructure/repositories/health_repository.py"
            ] = """from sqlalchemy import select
from backend.app.infrastructure.db.database import get_session_factory

async def probe()->None:
    async with get_session_factory()() as session:
        await session.execute(select(1))
"""
            files["backend/alembic/versions/.gitkeep"] = ""
        if not file_encryption:
            files.pop(APP + "security/file_encryption.py")
        # Compose a config without dormant auth requirements.
        key = APP + "config/config.py"
        src = files[key]
        src = (
            src[: src.index("@dataclass", src.index("class UserData"))]
            + """
@dataclass(frozen=True,slots=True)
class Config:
    app:App
    logger:Logger
    user_data:UserData
"""
            + ("    database:Database\n" if db else "")
            + ("    file_encryption_key:str\n" if file_encryption else "")
            + """
@lru_cache(maxsize=1)
def get_config()->Config:
    env=Env()
    env.read_env()
    mode=env.str("ENVIRONMENT","production")
    if mode not in {"development","test","production","staging","prod","local","dev"}:
        raise ValueError("Unknown environment")
    prod=mode in {"production","prod","staging"}
    logs=Logger(env.str("LOGS_OUTPUT_PATH","data/logs"),env.bool("LOG_BODY_ENABLED",False),env.bool("LOG_VERBOSE_HTTP",False))
    if prod and (logs.log_body_enabled or logs.log_verbose_http):
        raise ValueError("Disable debug logs")
"""
        )
        if db:
            src += """
    db=Database(env.str("DB_HOST"),env.str("DB_USER"),env.str("DB_PASSWORD"),env.str("DB_NAME"),env.int("DB_PORT"),env.int("DB_POOL_SIZE",5),env.int("DB_MAX_OVERFLOW",10),env.int("DB_POOL_TIMEOUT",10))
    if (not 1<=db.db_port<=65535 or min(db.pool_size,db.pool_timeout)<1
        or db.max_overflow<0):
        raise ValueError("Invalid DB settings")
    if prod and (not db.password.strip() or db.password=="change-me-db-password"):
        raise ValueError("Set DB_PASSWORD")
"""
        if file_encryption:
            src += """
    key=env.str("FILE_ENCRYPTION_KEY")
    if prod and len(key.strip())<32:
        raise ValueError("Set FILE_ENCRYPTION_KEY")
"""
        src += (
            """
    return Config(
        App(env.str("PROJECT_NAME","app"),env.str("VERSION","0.1"),mode),logs,
        UserData(env.str("DATA_BASE_PATH","data"),
                 env.str("UPLOADS_PATH","data/uploads"))"""
            + (",db" if db else "")
            + (",key" if file_encryption else "")
            + ")\n"
        )
        files[key] = src
        files[APP + "config/__init__.py"] = (
            "from .config import Config as Config, get_config as get_config\n"
        )
        files.pop("compose.test.yml", None)
    key = APP + "main.py"
    src = files[key]
    if not auth:
        src = "".join(
            line
            for line in src.splitlines(True)
            if not any(
                x in line
                for x in ("admin_router", "auth_router", "ensure_admin_user_from_env")
            )
        )
    if not web:
        src = (
            src[: src.index('    @application.get("/favicon.svg")')]
            + "    return application\n\napp=create_app()\n"
        )
        files["Dockerfile"] = files["Dockerfile"].replace(
            "COPY frontend/ ./frontend/", ""
        )
    if not db:
        files[APP + "application/health.py"] = (
            "async def check_ready()->None:\n    return None\n"
        )
        src = src.replace(
            "from backend.app.infrastructure.db.database import close_database", ""
        ).replace("        await close_database()", "")
        files["backend/entrypoint.sh"] = '#!/bin/sh\nset -e\nexec "$@"\n'
    files[key] = src
    meta = files["pyproject.toml"].replace('name = "common"', f'name = "{name}"')
    meta = re.sub("description = .*", f'description = "{name} API"', meta)
    if not db:
        meta = re.sub(
            r'^    "(?:alembic|aiomysql|sqlalchemy).*\n', "", meta, flags=re.M
        )
    # MySQL 8 can require RSA during the first caching_sha2_password handshake,
    # including when the application has no user authentication of its own.
    if not (db or file_encryption):
        meta = re.sub(r'^    "cryptography.*\n', "", meta, flags=re.M)
    files["pyproject.toml"] = meta
    if web:
        files["frontend/index.html"] = files["frontend/index.html"].replace(
            ">App<", f">{name}<"
        )
    # The non-root container can initialize a named volume on Linux and Windows.
    compose = files["docker-compose.yml"].replace(
        "./data:/app/data", "app_data:/app/data"
    )
    compose = compose.replace(
        "volumes:\n  mysql_data:", "volumes:\n  app_data:\n  mysql_data:"
    )
    if not db:
        compose = (
            compose.split("  db:\n")[0]
            + "  backend:\n"
            + compose.split("  backend:\n")[1]
        )
        compose = (
            compose.split("    depends_on:")[0]
            + "    ports:"
            + compose.split("    ports:")[1]
        )
        compose = compose.replace("  mysql_data:\n", "")
    elif not adminer:
        compose = (
            compose.split("  adminer:\n")[0]
            + "  backend:\n"
            + compose.split("  backend:\n")[1]
        )
    omit = []
    if not auth:
        omit.extend(
            [
                "JWT_",
                "AUTH_",
                "LOGIN_",
                "TEMP_PASSWORD",
                "BOOTSTRAP_",
                "ALLOW_PASSWORD",
                "FORCE_RELOGIN",
            ]
        )
        if not file_encryption:
            omit.append("FILE_ENCRYPTION")
    if not db:
        omit.extend(["DB_", "MYSQL_", "RUN_MIGRATIONS"])
    if not adminer:
        omit.append("ADMINER_HOST_PORT")
    files["docker-compose.yml"] = "".join(
        line
        for line in compose.splitlines(True)
        if not line.strip().startswith(tuple(omit))
    )
    values = dict(
        PROJECT_NAME=name,
        COMPOSE_PROJECT_NAME=name,
        DB_NAME=name.replace("-", "_"),
        DB_USER=name.replace("-", "_"),
        BACKEND_HOST_PORT=str(backend_port),
        MYSQL_HOST_PORT=str(db_port),
        ADMINER_HOST_PORT=str(adminer_port),
        DB_HOST="127.0.0.1",
        DB_PORT=str(db_port),
    )
    env = {}
    for line in files[".env.example"].splitlines():
        if line and not line.startswith(("#", *omit)):
            k, v = line.split("=", 1)
            env[k] = values.get(k, v)

    def dump() -> str:
        return "".join(f"{k}={v}\n" for k, v in env.items())

    files[".env.example"] = dump()
    for k in env:
        if k.endswith(("_SECRET", "_PASSWORD", "_KEY")):
            env[k] = secrets.token_hex(32) + (
                "!Az1" if k == "BOOTSTRAP_ADMIN_PASSWORD" else ""
            )
    files[".env"] = dump()
    files[".github/workflows/ci.yml"] = """name: Service checks
on: [push, pull_request]
permissions:
  contents: read
jobs:
  checks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv sync --locked --group dev
      - run: uv run ruff check backend tools
      - run: uv run ruff format --check backend tools
      - run: uv run mypy
      - run: uv run pytest -q -m "not integration"
      - run: docker build .
"""
    files["README.md"] = f"""# {name}

Профиль {profile}. Запуск через `docker compose up -d --build`.
API доступен по адресу http://127.0.0.1:{backend_port}/docs.
Проверки `uv run pytest -q` и `uv run mypy`.
Переменные окружения и уникальные пароли находятся в локальном `.env`.
См. AGENTS.md для правил разработки.
"""
    if db:
        files["README.md"] += (
            "\nМодули создаёт uv run python -m tools.new_feature <name>.\n"
        )
    if auth:
        files["README.md"] += (
            "\n"
            + (ROOT / "README.md")
            .read_text(encoding="utf8")
            .split("## Обновление и безопасность")[1]
            .split("## Проверки и архитектура")[0]
        )
        files["README.md"] += (
            "\nПроверка с MySQL через `uv run python -m tools.check_mysql`.\n"
        )
    return files


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--parent", type=Path, default=ROOT.parent)
    parser.add_argument("--profile", choices=["minimal", "api", "web"], default="web")
    for flag in ["auth", "jobs", "adminer", "file-encryption", "dry-run"]:
        parser.add_argument("--" + flag, action="store_true")
    for port, default in [("backend", 8001), ("db", 3306), ("adminer", 8080)]:
        parser.add_argument("--" + port + "-port", type=int, default=default)
    options = vars(parser.parse_args())
    name = options["name"]
    if not re.fullmatch("[a-z][a-z0-9]*(-[a-z0-9]+)*", name) or len(name) > 32:
        parser.error("Use a lowercase project slug, maximum 32 characters")
    ports = {options[key] for key in ("backend_port", "db_port", "adminer_port")}
    if len(ports) != 3 or min(ports) < 1 or max(ports) > 65535:
        parser.error("Choose distinct ports in 1..65535")
    dest = options.pop("parent").resolve() / name
    if dest.exists() or dest.is_symlink():
        parser.error(f"Destination already exists: {dest}")
    dry = options.pop("dry_run")
    files = render(**options)
    if not dry:
        dest.mkdir(parents=True, exist_ok=False)
        for key, data in files.items():
            path = dest / key
            path.parent.mkdir(parents=True, exist_ok=True)
            if key == ".env":
                path.touch(mode=0o600, exist_ok=False)
            path.write_text(data, encoding="utf8", newline="\n")
        environment = os.environ.copy()
        for k in [
            "VIRTUAL_ENV",
            "UV_PROJECT",
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "UV_PROJECT_ENVIRONMENT",
            "PYTHONPATH",
            "COMMON_TEST_PASSWORD",
        ]:
            environment.pop(k, None)
        for command in [
            ["git", "init", "-q"],
            ["uv", "lock"],
            ["uv", "sync", "--locked", "--group", "dev"],
            [
                "uv",
                "run",
                "--locked",
                "ruff",
                "check",
                "--fix",
                "--select",
                "I,F401",
                "backend",
            ],
            ["uv", "run", "--locked", "ruff", "format", "backend"],
            ["uv", "run", "--locked", "ruff", "check", "backend"],
            ["uv", "run", "--locked", "mypy"],
            ["uv", "run", "--locked", "pytest", "-q", "-m", "not integration"],
        ]:
            subprocess.run(command, cwd=dest, check=True, env=environment)
    sys.stdout.write(f"{dest} ({len(files)} files)\n")


if __name__ == "__main__":
    main()
