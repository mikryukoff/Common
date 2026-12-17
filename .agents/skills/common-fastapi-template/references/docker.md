# Локальный запуск и Compose

Начни с проверки профиля и доступных сервисов. Используй существующий `.env`.
Если в исходном Common его нет, подготовь локальную копию `.env.example`
с собственными секретами. Не печатай содержимое `.env` и развёрнутый Compose
с секретами. Новые проекты получают заполненный `.env` от генератора.

## Локальный Uvicorn

Установи зависимости через `uv sync --locked --group dev`. В `minimal` сразу
переходи к Uvicorn. Для локальной работы с MySQL из Compose укажи
`DB_HOST=127.0.0.1` и `DB_PORT`, равный `MYSQL_HOST_PORT`.
Проверь целевую базу перед применением ревизий.

```sh
docker compose up -d db --wait
uv run alembic -c backend/alembic.ini upgrade head
```

```sh
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

## Запуск контейнеров

```sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Внутри сети Compose backend подключается к `db:3306`. Выбери отдельные
`COMPOSE_PROJECT_NAME`, `BACKEND_HOST_PORT`, `MYSQL_HOST_PORT` и
`ADMINER_HOST_PORT` для соседних проектов. По умолчанию backend доступен
на `127.0.0.1:8001`. При наличии Adminer используй
`docker compose --profile tools up -d adminer`.

Сохрани двухэтапную сборку на Python 3.13 slim, закреплённую версию uv,
`uv.lock`, запуск от `appuser` и healthcheck. В исходном Common проверь
права на запись в `./data`. Сгенерированные сервисы используют том `app_data`.
Профили с MySQL ожидают готовности БД. При `RUN_MIGRATIONS=true`
`backend/entrypoint.sh` применяет ревизии перед стартом приложения.
Для нескольких реплик выполняй миграции один раз при развёртывании.

## Диагностика

Проверь `/health` для ответа процесса, `/version` для версии из конфигурации
и `/ready` для готовности обязательных зависимостей. В `minimal` БД
не проверяется. В `api` без auth достаточно SQL-запроса, при auth проверяется
таблица сессий. При недоступности БД на старте lifespan может прервать запуск
до открытия HTTP. При последующем отказе БД ожидай 503 от `/ready`.
Проверь также целевой сценарий, `/docs` и для `web` интерфейс `/`.
