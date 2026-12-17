# Транзакции и миграции

Применяй в проектах с MySQL. В `api` без авторизации начальный каталог
ревизий пуст. В Common и сборках с auth первая ревизия — `001_users_audit`.

## Владелец транзакции

- В `backend/app/api/dependencies.py` используй тип `DbSession`. Он задаёт
  `Depends(get_async_session, scope="function")`. Это позволяет обработать
  ошибку commit до отправки клиенту успешного ответа и cookie.
- Передавай одну сессию репозиториям изменения и обязательного аудита.
  Репозиторий может выполнить `flush()` для получения ID. Завершением
  транзакции HTTP управляет `backend/app/infrastructure/db/database.py`.
  Проверь откат изменения при отказе обязательного аудита.
- Для отказа во входе, блокировки и отказа по роли используй `record_denial`
  из `backend/app/application/security/audit_service.py`. У события отдельная
  транзакция, иначе rollback запроса удалит и запись об отказе.
- Для автономной задачи используй `async with get_session_factory().begin()`
  на уровне сценария. Не сохраняй DI-сессию для работы после ответа.
  При ошибке отката или записи не сообщай об успешном завершении операции.

## Изменение схемы

Проверь хост и имя БД без вывода секретов. Для генерации используй отдельную
БД с текущей предыдущей схемой. Зарегистрируй модель через
`backend/app/infrastructure/db/models/__init__.py`. Пакет импортируется
в `backend/alembic/env.py` для заполнения `Base.metadata`.

```sh
uv run alembic -c backend/alembic.ini current
uv run alembic -c backend/alembic.ini heads
uv run alembic -c backend/alembic.ini revision --autogenerate -m "add product"
```

Проверь `upgrade()` и `downgrade()`, особенно удаления и перенос данных.
Для новой таблицы убедись, что ревизия не пуста и не затрагивает чужие таблицы.

```sh
uv run alembic -c backend/alembic.ini upgrade head
uv run alembic -c backend/alembic.ini check
```

Проверь чтение и запись, установку с нуля и обновление с предыдущей версии.
При изменении URL подключения сохрани экранирование `%` для конфигурации Alembic.

Ревизия `e2bfbaf7bfd5` создаёт `auth_grants` и `login_windows`,
удаляет `users.temporary_password`. Перед обновлением существующей БД нужна
резервная копия. Хеши остаются, откат вернёт только пустой столбец.
При переходе старые JWT потребуют нового входа.
