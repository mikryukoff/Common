"""These checks travel with the skill, including in the minimal profile."""

import re
from pathlib import Path

SKILL = Path(__file__).resolve().parents[3] / ".agents/skills/common-fastapi-template"


def test_skill_reference_links() -> None:
    entry = (SKILL / "SKILL.md").read_text(encoding="utf8")
    references = set(re.findall(r"\]\((references/[^)#]+\.md)\)", entry))
    assert references
    actual = {
        p.relative_to(SKILL).as_posix() for p in (SKILL / "references").glob("*.md")
    }
    assert references == actual
    for name in references:
        assert (SKILL / name).read_text(encoding="utf8").strip(), name
