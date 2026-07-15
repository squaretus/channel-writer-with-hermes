# telegram-channel

Автономный контент-менеджер: личные TG-аккаунты (Telethon, read-only) и RSS собирают новости
в Postgres → Hermes Agent (MCP-тулы, свой cron) ресёрчит, готовит черновики и после одобрения
владельца постит в TG-канал. Стек: FastAPI + Next.js, деплой — Docker Compose. n8n не используется.

## Запуск

```bash
docker compose up -d --build                     # весь стек (как на сервере)
docker compose up -d db                          # только Postgres для нативного запуска
# backend (из backend/)
.venv/bin/python -m pytest -q                    # тесты
.venv/bin/alembic upgrade head                   # миграции
.venv/bin/uvicorn app.main:app --reload          # API :8000
.venv/bin/python listener_main.py                # listener (отдельный процесс)
# frontend (из frontend/)
npm run dev                                      # админка :3000 (проксирует /api → :8000)
```

## Документация

- Карта проекта (стек, команды, структура, индекс модулей, базовый образ): `.claude/rules/ARCHITECTURE.md`
- Операционная память (modules / features / bugs / decisions / runbooks): `.claude/docs/`
- Дизайн-планы и спеки: `docs/superpowers/` (в .gitignore, только локально)

@.claude/rules/ARCHITECTURE.md

## Соглашения

- **Граница системы — только Telethon** (`app/telegram/`): остальная логика чистая, тестируется без
  сети; Telethon-импорты в `normalize.py`/сервисы не тащить.
- **Read-only юзер-аккаунт**: ничего не пишет/не шлёт (риск бана); постинг — только ботом через MCP-тулы.
- **UUIDv7 PK везде** (`uuid6.uuid7`, app-side); core-insert не применяет ORM-дефолт — id задавать явно.
- **Дедуп централизованно**: `content_hash(title, url)` + UNIQUE `messages.hash` + `ON CONFLICT DO NOTHING`.
- **Бизнес-логика — на backend** (`app/services/*` + pydantic-схемы); фронт — отображение,
  серверные 409/422 показывает тостами как есть.
- **Лайв = SSE, не WebSockets**; SSE-ответ обязан нести `Cache-Control: no-transform`
  (`services/sse.py::sse_headers()`), иначе Next.js-прокси буферизует стрим и лента виснет.
- **Frontend UI = shadcn/OriginUI на Tailwind v4**; бренд-акцент — `accent`, shadcn-нейтральный
  «accent» (hover) в компонентах заменять на `muted`; кнопки — через `Button`; уведомления — `lib/toast`.
- **Списки — клиентская `Pagination`**, но фильтры ленты (статус/канал) — серверные (`?status=&channel=`).
- **Прокси аккаунта — опциональный, без silent-fallback**: режим коннекта всегда явный из конфига.
- **Listener — отдельный процесс** (не Procrastinate-джоба); web и listener развязаны через Postgres.
- **Фоновые задачи — Procrastinate** (Postgres-очередь, сервис `worker`); схему очереди воркер
  накатывает сам, в Alembic её нет.
- **Qdrant/embedding недоступны → ilike-фолбэк**, без падений (RAG-поиск деградирует мягко).
- **Секреты не коммитим**: `parse_tg/` (creds, `.session`, tdata), `backend/.env`, `scripts/`.
- **Тесты — pytest в стиле `backend/tests/`** (русские docstring/assert, моки только на границе
  Telethon); перед написанием тестов подключай skill `test-pytest`.
- **Внешние библиотеки** (Telethon, FastAPI, SQLAlchemy, Hermes Agent) — перед правкой API сверяйся
  через Context7/веб: Telethon v1.x и v2 несовместимы; Hermes Agent вышел в 2026.
