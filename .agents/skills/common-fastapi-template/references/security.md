# Авторизация и служебные операции

Применяй при наличии `backend/app/api/routers/auth.py`.
Сценарии реализованы в `backend/app/application/services/auth_service.py`,
состояние хранит `backend/app/infrastructure/repositories/session_repository.py`.

## Вход и отзыв сессий

- Передавай access и refresh JWT через httpOnly cookies. UI использует
  `credentials: "include"`. Для защищённых маршрутов используй
  `get_current_user` и при необходимости `require_roles`.
- При создании пользователя выдай временный пароль один раз. Храни только
  хеш. Используй `hash_async` и `verify_async` из `backend/app/security/passwords.py`.
  Проверка сложности через `validate_password` общая для схемы и сервиса.
- При временном пароле `POST /auth/login` возвращает 403 с
  `ForcePasswordResponse` и очищает cookie. Передай `change_password_token`
  и `new_password` в `POST /auth/change-password`. После смены войди заново.
  При двух одновременных попытках с одним токеном успешна только одна.
- Refresh заменяет пару JWT. Проверяй отказ повторному refresh и старому
  access. Logout отзывает конкретную сессию через refresh cookie. Смена
  пароля, роли и активности отзывает все сессии пользователя.
- Состояние входов и одноразовых токенов разделяется процессами через MySQL.
  Попытка резервируется до проверки пароля. При включённом
  `FORCE_RELOGIN_ON_RESTART` всем процессам одного развёртывания нужен
  общий `AUTH_RUNTIME_ID`. Меняй его при следующем развёртывании.
  Docker entrypoint автоматически задаёт ID в пределах одного контейнера.

## Администратор и обслуживание

`BOOTSTRAP_ENABLED=true` создаёт отсутствующую запись. В
`backend/app/application/security/bootstrap_admin.py` существующая запись
остаётся без изменений, включая пароль, роль, активность и требование смены
пароля. `BOOTSTRAP_ADMIN_RESET_PASSWORD_ON_START=false` обязателен в production.
Не используй перезапуск для восстановления доступа.

При явной задаче восстановления проверь целевую БД и `BOOTSTRAP_ADMIN_USERNAME`.
Команда интерактивно задаёт новый пароль существующей записи, возвращает
роль admin, активирует пользователя, снимает требование смены пароля
и отзывает все его сессии. Пароль не передавай аргументом командной строки.

```sh
uv run python -m backend.scripts.manage reset-admin
```

Для удаления истёкших сессий и устаревших окон входа предназначена отдельная
команда. Расписание в шаблоне отсутствует.

```sh
uv run python -m backend.scripts.manage prune
```

В production используй TLS, `AUTH_COOKIE_SECURE=true`, отключи
`LOG_BODY_ENABLED` и `LOG_VERBOSE_HTTP`. Сохраняй проверки
`backend/app/config/config.py`. Выдавай независимые случайные ключи
длиной минимум 32 символа и пароль bootstrap минимум 12 символов.
При переносе зашифрованных данных сохрани доступ к исходному ключу.
