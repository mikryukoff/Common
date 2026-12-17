# Служебные команды

Запускайте из корня репозитория с конфигурацией целевой БД.
В проектах с авторизацией доступны интерактивное восстановление
bootstrap-администратора и очистка просроченных сессий и окон входа.

```bash
uv run python -m backend.scripts.manage reset-admin
uv run python -m backend.scripts.manage prune
```

Подробности и последствия описаны в README проекта Common.
