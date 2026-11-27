---
paths:
  - "backend/tests/**"
---

# Testing Standards

## File layout
- Test files: `test_*.py`.
- One behavior per test function.

## Writing
- Use plain `assert`.
- Add tests for new parsing, export, or serialization logic.
- Mark tests hitting external services with `@pytest.mark.integration`
  (registered in `pyproject.toml`).
- `asyncio_mode = "auto"`: write `async def test_...` without
  `@pytest.mark.asyncio`.
- Unit tests mock repositories; no live database required.
- Type-hint test functions (`-> None`).

## Examples

```python
    # Correct
    def test_normalize_whitespace_collapses_spaces() -> None:
        assert normalize_whitespace("  a   b ") == "a b"

    @pytest.mark.integration
    async def test_login_against_real_db() -> None:
        ...

    # Wrong
    def test_stuff():
        assert True
```