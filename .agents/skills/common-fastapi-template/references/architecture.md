# Архитектура Common

Все пути ниже отсчитываются от корня репозитория. Импортируй через
`backend.app.*`. Относительные импорты допустимы для реэкспорта в `__init__.py`.

| Слой в `backend/app/` | Ответственность |
| --- | --- |
| `api/routers/`, `api/schemas/` | HTTP и валидация. Возвращай схемы Pydantic. ORM допустима в параметрах DI |
| `application/services/` | Оркестрация сценария, проверка условий и вызов репозиториев |
| `domain/` | Чистые правила и модели без FastAPI, Pydantic, SQLAlchemy и I/O |
| `infrastructure/` | ORM, репозитории, файлы и внешний I/O. Без импортов application и api |
| `security/` | Пароли, токены, лимиты и шифрование при наличии этих компонентов |
| `config/`, `shared/` | Конфигурация и сквозные утилиты без бизнес-логики |

Application может импортировать infrastructure. Запросы к БД оставляй
в репозиториях. Собирай сервисы в `backend/app/api/dependencies.py`.
Для примера в профиле с auth проследи вызов из `backend/app/api/routers/admin.py`
в `backend/app/application/services/admin_users_service.py` и затем
в `backend/app/infrastructure/repositories/user_repository.py`.

Получай настройки через кешированный `get_config()` из `backend.app.config`.
При подмене окружения в тестах учитывай кеш и уже созданные зависимости.
HTTP middleware находится в `backend/app/api/middleware/`,
установка cookie — в `backend/app/api/cookies.py` при наличии auth.

## Ошибки и наблюдаемость

Базовые ошибки определены в `backend/app/shared/exceptions.py`.
Для прикладных ошибок используй `ApplicationError` со стабильными
`error_code`, `status_code` и `details`. Сохраняй контракт `ErrorResponse`
и `request_id` через `backend/app/api/exception_handlers.py`.
Учитывай особый ответ 403 при первом входе с временным паролем.

Используй `get_logger(__name__)` из `backend.app.shared.logging_config`.
Для ожидаемых 4xx достаточно компактного события. В ошибках валидации
сохраняй только безопасные сведения о поле и типе ошибки. Исходные `input`,
`ctx`, текст исключения и пользовательские сообщения валидаторов могут
содержать секреты. Проверяй отсутствие контрольного значения и в логах,
и в теле 422. Файловые и сетевые обработчики логов не должны блокировать запрос.
