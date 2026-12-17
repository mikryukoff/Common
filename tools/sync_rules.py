"""Synchronize rule bodies while retaining the editor-specific metadata."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sync(*, check: bool) -> list[Path]:
    differences = []
    sources = sorted((ROOT / ".codex/rules").glob("[0-9]*.md"))
    if not sources:
        raise FileNotFoundError(f"No source rules in {ROOT / '.codex/rules'}")
    for source in sources:
        text = source.read_text(encoding="utf8")
        body = text[text.index("# ") :]
        for folder, ext in [(".claude", "md"), (".cursor", "mdc")]:
            path = ROOT / folder / "rules" / f"{source.stem}.{ext}"
            existing = path.read_text(encoding="utf8") if path.exists() else ""
            target = text if ext == "md" else existing.partition("# ")[0] + body
            if existing != target:
                differences.append(path)
                if not check:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(target, encoding="utf8")
    return differences


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    changed = sync(check=args.check)
    if args.check and changed:
        raise SystemExit(f"Out of sync: {changed}")
