"""Keep Common's architectural conventions executable without extra dependencies."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "app"
FORBIDDEN = {
    "domain": {
        "fastapi",
        "sqlalchemy",
        "pydantic",
        "starlette",
        "os",
        "pathlib",
        "httpx",
        "api",
        "application",
        "infrastructure",
        "security",
        "shared",
        "config",
    },
    "application": {"api", "fastapi", "starlette"},
    "infrastructure": {"api", "application", "fastapi", "starlette"},
    "shared": {"api", "application", "infrastructure", "fastapi", "starlette"},
}


def violations(path: Path, source: str) -> list[str]:
    layer = path.parts[0]
    errors = []
    imports = {}
    for node in ast.walk(ast.parse(source)):

        def report(reason: str, node: ast.AST = node) -> None:
            errors.append(f"{path}:{node.lineno} {reason}")

        if isinstance(node, (ast.Import, ast.ImportFrom)):
            prefix = ""
            if isinstance(node, ast.ImportFrom):
                if node.level and (path.name != "__init__.py" or node.level > 1):
                    report("relative import")
                prefix = (node.module or "") + "."
            for alias in node.names:
                full = prefix + alias.name
                imports[alias.asname or alias.name] = full
                root = full.removeprefix("backend.app.").split(".")[0]
                if root in FORBIDDEN.get(layer, set()):
                    report(f"forbidden import {full}")
                if root in {"loguru", "logging"} and path.name != "logging_config.py":
                    report("use get_logger")
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            name = imports.get(name, name)
            if name in {"print", "logging.getLogger", "logging.basicConfig"}:
                report("use structured logging")
            if layer in {"api", "application"} and (
                name.endswith(
                    (".execute", ".scalars", ".scalar", ".commit", ".rollback")
                )
                or name.startswith("sqlalchemy.")
                and name.split(".")[-1]
                in {"select", "text", "delete", "insert", "update"}
            ):
                report("SQL belongs in repositories")
            if layer == "domain" and name in {"open", "input"}:
                report("domain I/O")
        if (
            isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef))
            and "routers" in path.parts
        ):
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and ast.unparse(dec.func).startswith(
                    "router."
                ):
                    model = next(
                        (k.value for k in dec.keywords if k.arg == "response_model"),
                        None,
                    )
                    for annotation in (model, node.returns):
                        if (
                            annotation is None
                            or not any(
                                imports.get(item.id, "").startswith(
                                    "backend.app.api.schemas."
                                )
                                for item in ast.walk(annotation)
                                if isinstance(item, ast.Name)
                            )
                            or "ORM" in ast.unparse(annotation)
                        ):
                            report("use API response schema")
        if isinstance(node, ast.ClassDef) and path.name == "exceptions.py":
            if node.name.endswith("Error") and node.name != "ApplicationError":
                if not any(
                    ast.unparse(b).endswith("Error") and ast.unparse(b) != "Exception"
                    for b in node.bases
                ):
                    report("invalid application error")
    return errors


def test_project_boundaries() -> None:
    errors = [
        error
        for path in ROOT.rglob("*.py")
        for error in violations(path.relative_to(ROOT), path.read_text(encoding="utf8"))
    ]
    assert not errors, errors


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("domain/x.py", "from backend.app import infrastructure"),
        ("infrastructure/x.py", "import backend.app.application"),
        ("application/x.py", "from sqlalchemy import select as q; q(1)"),
        ("api/x.py", "session.execute(stmt)"),
        ("api/routers/x.py", "@router.get('/')\ndef x()->UserORM: ..."),
        ("application/x.py", "print(1)"),
        ("domain/x.py", "from .x import y"),
        ("application/exceptions.py", "class BadError(Exception): ..."),
    ],
)
def test_detector_rejects_known_violations(path: str, code: str) -> None:
    assert violations(Path(path), code)
