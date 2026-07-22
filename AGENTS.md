# telegram-channel

Автономный контент-менеджер: личные TG-аккаунты (Telethon, read-only) и RSS собирают новости
в Postgres → Hermes Agent (MCP-тулы, свой cron) ресёрчит, готовит черновики и после одобрения
владельца постит в TG-канал. Стек: FastAPI + Next.js, деплой — Docker Compose. n8n не используется.

## Запуск

```bash
docker compose up -d --build                     # весь стек (как на сервере)
docker compose -f compose.yaml -f compose.local-ui.yaml up -d db   # Postgres с портом наружу
# backend (из backend/)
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

- **Граница системы — только Telethon** (`app/telegram/`): остальная логика чистая и работает без
  сети; Telethon-импорты в `normalize.py`/сервисы не тащить.
- **Read-only юзер-аккаунт**: ничего не пишет/не шлёт (риск бана); постинг — только ботом через MCP-тулы.
- **Backend держит рельсы, тему и стиль выбирает агент.** Рельса по сути одна — дубль того же
  МАТЕРИАЛА не выйдет дважды (`services/event_dedup.py`: same_source / same_url / semantic по
  title+summary; упоминание темы внутри нового материала дублем НЕ считается). Плюс техническая
  запись прохода (`editorial_runs`, экран «Прогоны») и сбор источников из реально прочитанных внешних
  URL (сколько нужно — 1..N — решает агент). Тема, ракурс, длина, структура, тон, число источников и
  решение промолчать — за агентом. НИКАКИХ контент-гейтов сверх дедупа: не заводи ни тематических
  фильтров, ни стилевых/языковых/evidence-гейтов, ни лимитов попыток — это ровно то, что выпилили
  19.07.2026 (теговый дедуп выдавливал агента на off-topic, пословная сверка цитат и «два домена»
  давали ~30% пустых часов).
- **UUIDv7 PK везде** (`uuid6.uuid7`, app-side); core-insert не применяет ORM-дефолт — id задавать явно.
- **Дедуп новостей централизованно**: `content_hash(title, url)` + UNIQUE `messages.hash` +
  `ON CONFLICT DO NOTHING` — это про «та же ЗАПИСЬ»; про «тот же ИНФОПОВОД» — `event_dedup`.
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
- **Конфиг — через `.env`, НЕ инлайном в compose** (правило владельца, 08.07.2026). Любая новая
  app-настройка добавляется в `.env`/`.env.example`, сервис читает её через `env_file: .env`.
  Единственное разрешённое исключение — **per-service раздача секретов агентским контейнерам**
  (`mcp-*`, `hermes-*`): им `env_file` не дают вовсе, потому что он отдал бы контейнеру ВЕСЬ файл,
  включая чужие токены, и обнулил бы физическую изоляцию personal/editorial. Там `environment:`
  делает ровно две вещи: маппит секрет в per-service имя (`MCP_BEARER_TOKEN: ${PERSONAL_MCP_TOKEN}` —
  одно имя, разные значения в разных контейнерах) и задаёт identity сервиса (`MCP_PROFILE`).
  Значения при этом всё равно живут в `.env`. Сторонним образам (`searxng`) `env_file: .env` тоже
  не давать — утекут наши секреты в чужой контейнер.
- **Порты наружу — только `caddy`** (`127.0.0.1:${PORT_EXTERNAL}`). Проброс backend `:8000` и
  db `:5432` живёт ТОЛЬКО в `compose.local-ui.yaml` и включается явным `-f`: `ports` из базового
  `compose.yaml` невозможно убрать оверрайдом, поэтому в базу их класть нельзя — прод унаследует.
- **Тестов в проекте НЕТ и мы их не пишем** (решение владельца, 16.07.2026): `backend/tests/` удалён,
  pytest убран из зависимостей. Глобальное «написание тестов обязательно» и скиллы `test-pytest` /
  `superpowers:test-driven-development` здесь не применяются. Проверка — ревью + живой прогон.
- **Внешние библиотеки** (Telethon, FastAPI, SQLAlchemy, Hermes Agent) — перед правкой API сверяйся
  через Context7/веб: Telethon v1.x и v2 несовместимы; Hermes Agent вышел в 2026.
