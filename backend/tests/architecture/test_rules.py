from pathlib import Path

import pytest

from tools import sync_rules
from tools.sync_rules import sync

ROOT = Path(__file__).resolve().parents[3]
RULE_NAMES = (
    "000-core",
    "100-python",
    "110-fastapi",
    "120-domain",
    "200-tests",
    "210-migrations",
    "300-docker",
)


def test_agent_instructions_are_present() -> None:
    assert (ROOT / "AGENTS.md").is_file()
    for tree, extension in ((".codex", "md"), (".claude", "md"), (".cursor", "mdc")):
        for name in RULE_NAMES:
            path = ROOT / tree / "rules" / f"{name}.{extension}"
            assert path.is_file(), path
            assert path.read_text(encoding="utf8").strip(), path


def test_rule_trees_are_synchronized() -> None:
    assert not sync(check=True)


def test_sync_rejects_missing_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync_rules, "ROOT", tmp_path)
    with pytest.raises(FileNotFoundError):
        sync(check=True)
