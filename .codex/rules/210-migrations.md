---
paths:
  - "backend/alembic/**"
  - "backend/app/infrastructure/**"
---

# Database Schema Rules

## Migrations
- Create schema changes only as Alembic revisions in `backend/alembic/versions/`.
- Never modify tables by hand, even in dev.
- Generate with
  `uv run alembic -c backend/alembic.ini revision --autogenerate -m "<message>"`.

## Repositories
- Access DB only through repositories in
  `backend/app/infrastructure/repositories/`.
- No raw SQL or `session.execute(...)` in `api/` or `application/`. Keep
  queries in repositories.

## Examples
```bash
# Correct
uv run alembic -c backend/alembic.ini revision --autogenerate -m "add users.phone"
uv run alembic -c backend/alembic.ini upgrade head
```

```python
# Wrong — raw SQL outside infrastructure
async def get_user(db: AsyncSession, uid: int):
    return await db.execute(text("SELECT * FROM users WHERE id = :id"), {"id": uid})
```
## Transactions
Use DbSession with function scope in dependencies. Repositories flush only.
Background tasks own their transaction. Audit denials independently.
