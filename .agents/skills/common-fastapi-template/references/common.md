# Справочник по шаблону Common

Пути и команды описывают исходный Common. При переносе сопоставь их с
соответствующими точками входа целевого проекта.

## Карта переиспользования

| Задача | Куда смотреть в Common |
| --- | --- |
| Точка входа, lifespan, middleware, подключение роутеров и статики | `backend/app/main.py`, `create_app`, `lifespan` |
| Сборка зависимостей и проверка роли | `backend/app/api/dependencies.py`, `get_auth_service`, `get_current_user`, `require_roles` |
| Пример сценария с записью и аудитом | `api/routers/admin.py` → `application/admin_users_service.py` → `infrastructure/repositories/user_repository.py` и `application/security/audit_service.py` внутри `backend/app/` |
| Настройки, работа с БД и миграции | `backend/app/config/config.py`, `backend/app/infrastructure/db/database.py`, `backend/alembic/env.py` |
| Ошибки и логирование | `backend/app/shared/exceptions.py`, `backend/app/application/exceptions.py`, `backend/app/api/exception_handlers.py`, `backend/app/shared/logging_config.py` |
| Auth и bootstrap | `backend/app/api/routers/auth.py`, `backend/app/application/auth_service.py`, `backend/app/application/security/bootstrap_admin.py`, `backend/app/security/` |
| Статика, контейнеры, прокси | `frontend/`, `Dockerfile`, `docker-compose.yml`, `backend/entrypoint.sh`, `deploy/` |
| Тестовое окружение | `backend/tests/conftest.py`, секции pytest и Ruff в `pyproject.toml` |

Правила проекта лежат в `.codex/rules/`. Читай `000-core.md` всегда.
Для Python добавь `100-python.md`, для HTTP-слоя `110-fastapi.md`, для
домена `120-domain.md`, для тестов `200-tests.md`, для БД и Alembic
`210-migrations.md`, для Docker `300-docker.md`.

## Репозитории и миграции

- `get_async_session` в используемой Common зависимости завершает транзакцию
  после успешного запроса и откатывает при ошибке. Сервисы вызывают репозитории.
  Репозитории выполняют SQL и при необходимости `flush()`, чтобы получить
  идентификатор до записи аудита.
- Вынесенные из HTTP задачи, например bootstrap, открывают сессию через
  `get_session_factory`. При ошибке после rollback логируй и пробрасывай
  исключение согласно правилам проекта.
- Для новой таблицы зарегистрируй ORM-модель так, чтобы Alembic импортировал
  её через `backend/alembic/env.py`, а таблица была в `Base.metadata`.
  Генерируй ревизию на изолированной БД с актуальным предыдущим состоянием.
  Прочитай сгенерированные `upgrade()` и `downgrade()`, особенно удаление
  столбцов, перенос данных, ограничения и индексы. Начальная ревизия Common
  создаёт таблицы пользователей и аудита.

```sh
uv run alembic -c backend/alembic.ini current
uv run alembic -c backend/alembic.ini revision --autogenerate -m "describe change"
uv run alembic -c backend/alembic.ini upgrade head
```

## Auth, ошибки и логи

- Common использует access/refresh JWT в httpOnly cookies и
  `get_current_user` / `require_roles(...)` на защищённых маршрутах.
  Статика работает с тем же origin, а `frontend/js/api.js` отправляет cookie
  через `credentials: "include"`.
- Ошибки use case наследуют `ApplicationError` со стабильными `error_code`,
  `status_code` и `details`. Существующая ветка `POST /auth/login` для смены
  временного пароля отвечает 403 с `ForcePasswordResponse` и очищает
  auth cookies. Сохрани этот контракт при переносе auth.
- Используй `get_logger(__name__)` и существующее маскирование. Ожидаемые
  прикладные 4xx пишутся компактно без тел, заголовков и cookies.
  Оставь `LOG_BODY_ENABLED` и `LOG_VERBOSE_HTTP` выключенными в production.
- Для production задай собственные JWT-секреты, ключ шифрования и учётные
  данные. Сохрани проверки `load_config()`, TLS для secure cookies и
  `BOOTSTRAP_ADMIN_RESET_PASSWORD_ON_START=false`. Если bootstrap включён,
  проверь его роль и статус: при старте он применяет настройки к учётной записи
  с совпадающим именем. Пароль такой записи меняется при включённом флаге
  сброса.

## Локальный запуск и Compose

1. Подготовь `.env` из `.env.example` в новом проекте. Настройки включают
   `PROJECT_NAME`, `DB_*`, JWT, cookie и bootstrap. Для локального приложения
   используй доступный MySQL с `DB_HOST=localhost` или фактическим адресом.
   В Compose указывай имя сервиса MySQL, для Common это `db`.
2. Для локального запуска установи зависимости и примени миграции до запуска
   Uvicorn. Lifespan Common вызывает bootstrap до приёма запросов. Если
   bootstrap настроен, недоступная БД или отсутствующая схема могут сорвать
   старт приложения.
3. Для Compose сохрани ожидание healthy MySQL и запуск миграций из
   `backend/entrypoint.sh` при `RUN_MIGRATIONS=true`. Dockerfile использует
   multi-stage `python:3.13-slim`, закреплённую версию uv, `uv.lock`,
   пользователя `appuser` и healthcheck. Проверь доступ контейнера к
   примонтированному каталогу `data/`, куда входят логи.
4. Используй отличающийся `COMPOSE_PROJECT_NAME` для соседних проектов.
   Он изолирует имена ресурсов Compose. При одновременном запуске проверь
   также конфликты портов хоста. По умолчанию backend доступен на
   `127.0.0.1:8001` под Nginx, а Adminer включается через профиль `tools`.

Локальная проверка с настроенной MySQL:

```sh
uv lock  # после изменений pyproject.toml
uv sync --group dev
uv run pytest -q
uv run alembic -c backend/alembic.ini upgrade head
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

Проверка контейнеров из каталога проекта с настроенным `.env`:

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

После старта проверь `/health`, нужный endpoint и, если есть UI, загрузку
`/` и сценарий с cookie. Для диагностики используй логи затронутых сервисов.
Модульные тесты используют подмену репозиториев и обходятся без живой БД.
Тесты с внешними сервисами помечай `@pytest.mark.integration`; async-тесты
работают с `asyncio_mode=auto`.
