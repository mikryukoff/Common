"""Generate a read-only feature with a repository and explicit wiring."""

import argparse
import ast
import keyword
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend/app"


def generate(name: str, *, dry_run: bool = False) -> None:
    if (
        not re.fullmatch("[a-z][a-z0-9]*(_[a-z0-9]+)*", name)
        or keyword.iskeyword(name)
        or len(name) > 48
        or name
        in {
            "con",
            "prn",
            "nul",
            "aux",
            "users",
            "audit_log",
            "auth_grants",
            "login_windows",
            "docs",
            "openapi",
            "ready",
            "version",
        }
    ):
        raise ValueError("Use a short snake_case Python identifier")
    if not (APP / "infrastructure/db/database.py").exists():
        raise ValueError("A database profile is required")
    cls = "".join(part.capitalize() for part in name.split("_"))
    auth = (APP / "api/routers/auth.py").exists()
    guard = ", dependencies=[Depends(get_current_user)]" if auth else ""
    dep = ", get_current_user" if auth else ""
    files = {
        f"domain/models/{name}.py": f"""from dataclasses import dataclass

@dataclass(frozen=True,slots=True)
class {cls}:
    id:int
    name:str
""",
        f"infrastructure/db/models/{name}.py": f"""
from sqlalchemy.orm import Mapped,mapped_column
from sqlalchemy import String
from backend.app.infrastructure.db.database import Base

class {cls}ORM(Base):
    __tablename__="{name}"
    name:Mapped[str]=mapped_column(String(100))
""",
        f"infrastructure/repositories/{name}_repository.py": f"""
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.infrastructure.db.models.{name} import {cls}ORM
from backend.app.domain.models.{name} import {cls}

class {cls}Repository:
    def __init__(self,session:AsyncSession)->None:
        self.session=session

    async def get(self,item_id:int)->{cls}|None:
        row=await self.session.get({cls}ORM,item_id)
        return {cls}(row.id,row.name) if row else None
""",
        f"application/services/{name}_service.py": f"""
from backend.app.infrastructure.repositories.{name}_repository import (
        {cls}Repository,
    )
from backend.app.application.exceptions import NotFoundError
from backend.app.domain.models.{name} import {cls}

class {cls}Service:
    def __init__(self,repo:{cls}Repository)->None:
        self.repo=repo

    async def get(self,item_id:int)->{cls}:
        item=await self.repo.get(item_id)
        if item is None:
            raise NotFoundError("{cls} not found")
        return item
""",
        f"api/schemas/{name}.py": f"""from pydantic import BaseModel

class {cls}Out(BaseModel):
    id:int
    name:str
""",
        f"api/routers/{name}.py": f"""from fastapi import APIRouter,Depends
from backend.app.api.dependencies import get_{name}_service{dep}
from backend.app.api.schemas.{name} import {cls}Out
from backend.app.application.services.{name}_service import {cls}Service

router=APIRouter(prefix="/{name}",tags=["{cls}"]{guard})

@router.get("/{{item_id}}",response_model={cls}Out)
async def get_{name}(
    item_id:int, service:{cls}Service=Depends(get_{name}_service))->{cls}Out:
    item=await service.get(item_id)
    return {cls}Out(id=item.id,name=item.name)
""",
        f"../tests/unit/test_{name}_service.py": f"""from unittest.mock import AsyncMock
import pytest
from backend.app.application.services.{name}_service import {cls}Service
from backend.app.application.exceptions import NotFoundError
from backend.app.domain.models.{name} import {cls}

@pytest.fixture
def repo()->AsyncMock:
    return AsyncMock()

async def test_missing(repo:AsyncMock)->None:
    repo.get.return_value=None
    with pytest.raises(NotFoundError):
        await {cls}Service(repo).get(1)
    repo.get.assert_awaited_once_with(1)

async def test_get(repo:AsyncMock)->None:
    repo.get.return_value={cls}(1,"sample")
    assert (await {cls}Service(repo).get(1)).name=="sample"
""",
        f"../tests/api/test_{name}.py": f"""from unittest.mock import AsyncMock
from httpx import ASGITransport, AsyncClient
from backend.app.main import create_app
from backend.app.api.dependencies import get_{name}_service{dep}
from backend.app.domain.models.{name} import {cls}

async def test_endpoint()->None:
    app=create_app()
    service=AsyncMock()
    service.get.return_value={cls}(1,"sample")
    app.dependency_overrides[get_{name}_service]=lambda:service
    {"app.dependency_overrides[get_current_user]=lambda:object()" if auth else ""}
    async with AsyncClient(
        transport=ASGITransport(app=app),base_url="http://test") as client:
        response=await client.get("/{name}/1")
    assert response.json()=={{"id":1,"name":"sample"}}
""",
    }
    if any((APP / p).exists() for p in files):
        raise FileExistsError(name)
    main = "main.py"
    deps = "api/dependencies.py"
    models = "infrastructure/db/models/__init__.py"
    old = {p: (APP / p).read_text(encoding="utf8") for p in (main, deps, models)}
    anchor = "    application.include_router(health_router)"
    if (
        anchor not in old[main]
        or f"get_{name}_service" in old[deps]
        or f"{cls}ORM" in old[models]
    ):
        raise ValueError("Missing router registration or duplicate symbol")
    files[main] = old[main].replace(
        anchor,
        anchor
        + f"""
    from backend.app.api.routers.{name} import router as {name}_router
    application.include_router({name}_router)
""",
    )
    files[deps] = (
        old[deps]
        + f"""
def get_{name}_service(session:DbSession)->{cls}Service:
    from backend.app.infrastructure.repositories.{name}_repository import (
        {cls}Repository,
    )
    return {cls}Service({cls}Repository(session))
"""
    )
    files[deps] = files[deps].replace(
        "from fastapi import",
        f"from backend.app.application.services.{name}_service import "
        f"{cls}Service\nfrom fastapi import",
        1,
    )
    files[models] = (
        f"from backend.app.infrastructure.db.models.{name} import "
        f"{cls}ORM as {cls}ORM\n" + old[models]
    )
    for path, data in files.items():
        ast.parse(data, path)
    if not dry_run:
        for path, data in files.items():
            dest = APP / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("w" if path in old else "x", encoding="utf8") as stream:
                stream.write(data)
        paths = [str(APP / p) for p in files]
        for args in [["check", "--select", "I,UP", "--fix"], ["format"], ["check"]]:
            subprocess.run(
                ["uv", "run", "--locked", "ruff", *args, *paths], cwd=ROOT, check=True
            )
    sys.stdout.write(
        f"GET /{name}/{{item_id}}\n"
        "uv run alembic -c backend/alembic.ini revision "
        f"--autogenerate -m 'add {name}'\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    generate(args.name, dry_run=args.dry_run)
