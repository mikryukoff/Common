import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from tools.new_project import render


def project(profile: str, **options: bool) -> dict[str, str]:
    flags = {"auth": False, "adminer": False, "jobs": False, "file_encryption": False}
    return render(
        "sample",
        profile,
        backend_port=8521,
        db_port=3309,
        adminer_port=8999,
        **(flags | options),
    )


@pytest.mark.parametrize("profile", ["minimal", "api", "web"])
def test_generated_layout(profile: str) -> None:
    files = project(profile)
    assert ("frontend/index.html" in files) == (profile == "web")
    assert ("backend/app/api/routers/auth.py" in files) == (profile == "web")
    assert ("backend/alembic.ini" in files) == (profile != "minimal")
    assert "BACKEND_HOST_PORT=8521" in files[".env"]
    assert not any(p.startswith((".git/", ".sema/", ".venv/")) for p in files)
    assert files["AGENTS.md"] == Path("AGENTS.md").read_text(encoding="utf8")
    for tree in (".codex", ".claude", ".cursor"):
        rules = list((Path(tree) / "rules").glob("*"))
        assert rules, tree
        for rule in rules:
            if rule.is_file():
                assert files[rule.as_posix()] == rule.read_text(encoding="utf8")
    assert "tools/new_project.py" not in files
    assert "backend/tests/smoke/test_generation.py" not in files
    assert all(p == "data/.gitkeep" for p in files if p.startswith("data/"))
    for path, code in files.items():
        if path.endswith(".py"):
            compile(code, path, "exec")


@pytest.mark.parametrize(
    ("profile", "file_encryption", "required"),
    [
        ("api", False, True),
        ("web", False, True),
        ("minimal", False, False),
        ("minimal", True, True),
    ],
)
def test_runtime_cryptography(
    profile: str, file_encryption: bool, required: bool
) -> None:
    files = project(profile, file_encryption=file_encryption)
    metadata = tomllib.loads(files["pyproject.toml"])
    dependencies = metadata["project"]["dependencies"]
    assert any(re.match(r"^cryptography\b", dep) for dep in dependencies) is required


def test_generated_credentials_are_independent() -> None:
    first, second = project("web"), project("web")
    assert first[".env.example"] == second[".env.example"]
    for k, v in dict(line.split("=", 1) for line in first[".env"].splitlines()).items():
        if k.endswith(("_SECRET", "_PASSWORD", "_KEY")):
            assert len(v) >= 32
            assert v not in second[".env"] + first[".env.example"]


def test_api_options() -> None:
    files = project("api", auth=True, jobs=True, adminer=True)
    assert "backend/app/api/routers/auth.py" in files
    assert "backend/app/application/jobs/__init__.py" in files
    assert "adminer:" in files["docker-compose.yml"]
    assert "backend/app/security/file_encryption.py" in project(
        "minimal", file_encryption=True
    )


def test_no_overwrite(tmp_path: Path) -> None:
    cmd = [
        sys.executable,
        "-m",
        "tools.new_project",
        "sample",
        "--parent",
        str(tmp_path),
    ]
    subprocess.run([*cmd, "--dry-run"], check=True)
    target = tmp_path / "sample"
    assert not target.exists()
    target.mkdir()
    assert subprocess.run(cmd).returncode != 0
    assert not list(target.iterdir())


SKILL = Path(".agents/skills/common-fastapi-template")


@pytest.mark.parametrize(
    ("profile", "auth"),
    [
        ("minimal", False),
        ("api", False),
        ("api", True),
        ("web", True),
    ],
)
def test_generated_skill(profile: str, auth: bool) -> None:
    files = project(profile, auth=auth and profile == "api")
    for source in SKILL.rglob("*.md"):
        assert files[source.as_posix()] == source.read_text(encoding="utf8")
    assert "backend/tests/architecture/test_template_skill.py" in files
    # Compare the capability table with the actual output, including optional auth.
    label = "api --auth" if profile == "api" and auth else profile
    rows = files[(SKILL / "SKILL.md").as_posix()].splitlines()
    row = next(line for line in rows if line.startswith(f"| `{label}` |"))
    documented = set(re.findall(r"`tools\.(\w+)`", row))
    shipped = {
        Path(p).stem
        for p in files
        if p.startswith("tools/")
        and p.endswith(".py")
        and not p.endswith("__init__.py")
    }
    assert documented == shipped


@pytest.mark.parametrize(
    ("module", "guide"),
    [
        ("tools.new_project", "project-generation"),
        ("tools.new_feature", "feature-development"),
        ("tools.check_mysql", "testing"),
        ("tools.sync_rules", "testing"),
        ("backend.scripts.manage", "security"),
    ],
)
def test_skill_cli(module: str, guide: str) -> None:
    text = (SKILL / "references" / f"{guide}.md").read_text(encoding="utf8")
    help_text = subprocess.check_output(
        [sys.executable, "-m", module, "--help"], text=True
    )
    assert f"uv run python -m {module}" in text
    options = set(re.findall(r"--[\w-]+", help_text)) - {"--help"}
    assert not (options - set(re.findall(r"--[\w-]+", text)))
    for choices in re.findall(r"\{([\w,-]+)\}", help_text):
        for choice in choices.split(","):
            assert choice in text


def test_skill_source_paths() -> None:
    for guide in SKILL.rglob("*.md"):
        for path in re.findall(
            r"`((?:backend|tools)/[\w./-]+\.(?:py|ini|txt))`",
            guide.read_text(encoding="utf8"),
        ):
            assert Path(path).is_file(), (guide, path)


def test_documented_transaction_scope() -> None:
    from typing import get_args

    from backend.app.api.dependencies import DbSession
    from backend.app.application.security.audit_service import record_denial
    from backend.app.infrastructure.db.database import get_async_session

    guide = (SKILL / "references/database.md").read_text(encoding="utf8")
    session = get_args(DbSession)[1]
    assert session.dependency is get_async_session
    assert session.scope == "function"
    assert f'Depends({get_async_session.__name__}, scope="{session.scope}")' in guide
    assert f"`{record_denial.__name__}`" in guide
