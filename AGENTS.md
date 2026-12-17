# AGENTS.md

Шаблон-заготовка **Common** для новых проектов. Стек: Python 3.13 + FastAPI +
MySQL + uv. Все проекты используют одну слоистую структуру; при старте нового
проекта генератор переносит компоненты выбранного профиля.
Наличие БД, авторизации и UI проверяйте по файлам и README проекта.

Документация: `README.md`.

## Стек

- Python **3.13**, пакетный менеджер **`uv`**, FastAPI + Uvicorn.
- MySQL + SQLAlchemy **async** (`aiomysql`) + Alembic.
- Docker: multi-stage, база `python:3.13-slim`.

Импорты всегда от корня репозитория: `backend.app.*` (`PYTHONPATH=/app` в Docker).

## Команды

```bash
uv sync --group dev              # зависимости + тесты
uv lock                          # после правок pyproject.toml
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
uv run pytest -q
uv run alembic -c backend/alembic.ini upgrade head
docker compose up -d --build
```

- UI: `http://localhost:8000/`
- OpenAPI: `http://localhost:8000/docs`
- Backend снаружи — `127.0.0.1:8001` (под Nginx TLS). Adminer — профиль `tools`.

## Карта репозитория

```text
backend/app/api/            # HTTP-слой: роутеры, схемы, DI, обработчики ошибок
backend/app/application/    # сервисы: оркестрация use-case'ов, транзакции, jobs
backend/app/domain/         # чистая бизнес-логика (без фреймворков и I/O)
backend/app/infrastructure/ # I/O: БД, репозитории, внешние API, файлы, экспорт
backend/app/security/       # аутентификация, авторизация, шифрование, rate limit
backend/app/config/         # загрузка конфигурации из .env
backend/app/shared/         # утилиты: логирование, базовые ошибки, пути, нормализация
backend/tests/              # pytest; conftest задаёт тестовое окружение
backend/alembic/            # миграции БД
backend/scripts/            # одноразовые скрипты (не runtime)
frontend/                   # статика: html + js + css
data/                       # логи, вспомогательные файлы, не код
deploy/                     # nginx / certbot / скрипты сервера
```

**Правило зависимостей:** `api → application → domain ← infrastructure`.
`application` оркестрирует и **может** импортировать `infrastructure`
(репозитории, ORM-модели, фабрика сессий) — доступ к БД только через
репозитории. Обратных импортов нет: `domain` не знает про FastAPI и БД,
`infrastructure` не импортирует `application` и `api`, `application` не
импортирует `api`.

HTTP middleware находится в `api/middleware/`. Не добавлять в `shared` зависимости от фреймворков.

## Назначение слоёв

- **api** — принимает HTTP-запросы, валидирует вход/выход через схемы, вызывает `application`. Без бизнес-логики и работы с БД.
- **application** — оркестрация: `domain` + `infrastructure`, транзакции, jobs, фоновые задачи.
- **domain** — чистые модели и правила предметной области. Без HTTP, БД, фреймворков.
- **infrastructure** — внешний мир: БД, файлы, сторонние API, экспорт документов.
- **security** — аутентификация, авторизация, шифрование, rate limit.
- **config** — единая точка загрузки настроек из окружения.
- **shared** — сквозные утилиты без бизнес-смысла.

Новый endpoint: схема в `api/schemas/`, хендлер в `api/routers/`, логика в
`application/`, доступ к БД — через репозиторий. Сборка сервисов — в
`api/dependencies.py`.

## Контракт ошибок

Прикладные ошибки — подклассы `ApplicationError`
(`backend/app/shared/exceptions.py`, доменные — в
`backend/app/application/exceptions.py`) со стабильными `error_code`,
`status_code`, `details`. Ловятся в `register_exception_handlers`, ответ —
`ErrorResponse`. Не глотать исключения пустым `except` и не отдавать
произвольный `dict` вместо контракта.

`ENVIRONMENT=production` блокирует дефолтные секреты и небезопасные флаги.
Не ослаблять это «для удобства».

## Инструкции для агентов

Этот файл — общая инструкция Codex для всего репозитория. Перед работой с
затронутыми файлами прочитай соответствующие правила из `.codex/rules/`:

- `000-core.md` — всегда: стиль, запреты и Git.
- `100-python.md` — любой Python-код: импорты, логирование и ошибки.
- `110-fastapi.md` — `backend/app/api/**`: роутеры, схемы, DI и auth.
- `120-domain.md` — `backend/app/domain/**`: чистый доменный слой.
- `200-tests.md` — `backend/tests/**`: pytest, фикстуры и маркеры.
- `210-migrations.md` — `backend/alembic/**` и изменения доступа к БД:
  Alembic и репозитории.
- `300-docker.md` — Dockerfile, compose и `.dockerignore`.

Codex автоматически применяет только `AGENTS.md`; `.codex/rules/` —
репозиторный каталог правил, который этот файл предписывает читать по области
изменений. Правила в `.codex/rules/` синхронизированы с `.cursor/rules/` и
`.claude/rules/`; при изменении соглашения обновляй все три дерева.

Для навигации по коду используй `.agents/skills/sema-code-navigation/SKILL.md`,
когда Sema MCP доступен в текущей сессии.

## Semantic Search with Sema

This project may be indexed by Sema. When its MCP tools are available, use
`search_code` before reading files or running broad text searches. If they are
not available in the current Codex session, continue with normal repository
navigation; do not imply that Sema was used.

Workflow:

1. Start with `search_code` using a natural-language query about the intent
   (e.g., "where is the payment confirmation handled?"). It returns
   signatures only (~150 tokens), not whole files.
2. If you need the full source of a matched symbol, call `get_code` for that
   specific file/range.
3. Use `check_reuse` before writing a new helper — it checks whether a
   similar function already exists.
4. Use `repo_map` for a high-level structural overview when you are new to
   the repository.

Do not fall back to text search for conceptual questions while Sema is
available; use `search_code` first. Exact literal matches and negative checks
("no imports of X in layer Y") may use text search, since semantic search is
unreliable for proving absence.

If `repo_map` shows `function unknown`, the index is stale — run
`sema index .`.
