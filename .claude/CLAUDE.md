# telegram-channel — правила работы

Автономный контент-менеджер: личные TG-аккаунты онлайн (Telethon event-listener, read-only)
собирают новости из подписанных каналов → **Hermes Agent** (мозг, MCP-тулы, родной cron)
анализирует/ресёрчит/постит в TG-канал (позже Threads). **n8n не используется** (выкинут).

Компоненты: `backend/` (FastAPI + listener), `frontend/` (Next.js админка). Деплой — **Docker Compose**.
Текущий срез — **Срез 1** (фундамент: сбор → Postgres → админка с лайв-лентой). Hermes/MCP/постинг — далее.

## Стек

- **backend**: Python 3.12, FastAPI, SQLAlchemy 2 async + asyncpg, PostgreSQL, Alembic, Poetry,
  Telethon (`>=1.36,<2`), python-socks. Отдельный процесс `listener_main.py`.
- **frontend**: Next.js 15 + React 19 + Tailwind v4 (shadcn-стиль). Лайв — **SSE** (не WebSockets).
- Деплой: **Docker Compose** (`docker compose up -d --build` → db + backend + listener + frontend;
  `docker compose logs -f` — все части). MCP + Hermes — задел в compose (Срез 2). nginx — опц. TLS-фронт.

## Команды

```bash
# backend (из backend/)
.venv/bin/python -m pytest -q                    # тесты
.venv/bin/alembic upgrade head                   # миграции
.venv/bin/uvicorn app.main:app --reload          # API :8000
.venv/bin/python listener_main.py                # listener (отдельный процесс)
.venv/bin/python check_session.py                # проверка сессии аккаунта (read-only)

# frontend (из frontend/)
npm run dev                                       # админка :3000 (проксирует /api → :8000)
npm run build

# весь стек в Docker (как на сервере)
docker compose up -d --build
docker compose logs -f
# или только Postgres для natively-запуска backend/frontend
docker compose up -d db
```

## Паттерны

- **Граница системы — только Telethon** (`app/telegram/listener.py`, `telegram_reader.py`).
  Остальная логика чистая, тестируется без сети. Не тащи Telethon-импорты в `normalize.py`/сервисы.
- **UUIDv7 PK везде** — все `id` (PK и FK) наших моделей на UUIDv7 (`uuid6.uuid7`). Core-insert не
  применяет ORM-дефолт → в `save_message` id задаём явно.
- **Дедуп — централизованно** через `content_hash(title, url)` (`app/telegram/normalize.py`),
  UNIQUE на `messages.hash`, `INSERT … ON CONFLICT DO NOTHING`.
- **Read-only.** Юзер-аккаунт ничего не пишет/не шлёт (риск бана). Постинг — только ботом (Срез 2).
- **Frontend UI = shadcn/OriginUI на Tailwind v4.** Компоненты — в `src/components/ui/` (`button`,
  `dropdown-menu`, `Switch`…), в стиле 21st.dev. В `globals.css` есть slug shadcn-токенов
  (`--color-primary/secondary/destructive/muted/popover/border/input/ring/foreground…`), замапленный
  на тёмную палитру → вставки с 21st.dev заводятся почти как есть. **Палитра — «Aurora mix» (тёмная):**
  фон сине-зелёный (`--color-bg` `#08111a` … `--color-bg-tertiary`), три бренд-акцента —
  **A1 индиго `#818cf8`** (`--color-accent`/`--color-primary`/`ring`: кнопки, активный пункт меню,
  ссылки), **A2 янтарь `#f59e0b`** (`--color-accent-2`: тумблеры `Switch`, вторичные акценты),
  **A3 роза `#fb7185`** (`--color-accent-3`: бейджи/выделения). Серии дашборда `/usage` — своя палитра
  из этих же тонов (`useUsageSummary.SERIES_COLORS`). **ВАЖНО:** бренд-акцент — это `accent` (`text-accent`,
  `bg-accent/15`), а shadcn-нейтральный «accent» (hover/highlight) в компонентах заменяй на `muted` —
  иначе конфликт (ghost/outline красятся брендом). Новые кнопки — через `Button`
  (`variant` default/secondary/outline/ghost/destructive/link, `asChild`).
- **Списки — клиентская пагинация** через `components/ui/Pagination.tsx` (контролируемый:
  `page`/`pageSize` в стейте страницы, срез массива на месте). Показываем, когда элементов больше
  минимального размера страницы. Но **фильтры ленты (статус/канал) — СЕРВЕРНЫЕ** (`?status=&channel=`,
  опции каналов — `/admin/messages/channels`); клиентский только предикат на SSE-live-вставки.
  Не тащим TanStack Table, пока не нужна сортировка/ресайз колонок.
- **Бизнес-логика — на backend.** Правила (переходы статусов, guard'ы удаления, валидации url/текста,
  позиции/роли провайдеров) живут в `app/services/*` + pydantic-схемах; фронт — отображение и
  легковесные пре-валидации, серверные 409/422 показывает тостами как есть.
- **Прокси — опциональный, без silent-fallback.** Если `use_proxy` — идём через прокси бандла;
  сейчас пользователь выбрал `USE_PROXY=false` (прокси протух, риск принят). Не добавляй молчаливый
  фолбэк — режим коннекта всегда явный из конфига.
- **Лайв = SSE** (FastAPI `StreamingResponse` + опрос БД по курсору id; клиент — fetch-reader +
  backoff). Не вводи WebSockets — равняемся на blik. Фильтр даты — единый `period` (пресет | JSON-range).
  **SSE-ответ ОБЯЗАН нести `Cache-Control: no-transform`** (`services/sse.py::sse_headers()`): иначе
  Next.js-прокси (`next start`, `compress:true`) gzip'ит event-stream, БУФЕРИЗУЕТ его и лента виснет в
  браузере (curl без gzip при этом работает — обманка). Диагностируй лайв через браузер с `Accept-Encoding: gzip`.
- **Listener — отдельный процесс** (не Procrastinate-джоба): долгоживущие коннекты. Web и listener
  развязаны через Postgres.
- **Фоновые задачи — Procrastinate** (Postgres-очередь): сервис `worker` (тот же backend-образ,
  `python -m procrastinate --app=app.tasks.task_app worker`). Пока одна задача — индексатор новостей в
  Qdrant (`app/tasks/indexing.py`, periodic). Схему очереди воркер накатывает сам (в Alembic её нет).
- **RAG-поиск новостей — Qdrant** (`services/vector_store.py`, адрес `qdrant:6333` хардкодом, коллекция
  на модель+dims): нет embedding-провайдера / Qdrant недоступен → поиск на ilike-фолбэке, без падений.
- **Секреты `parse_tg/` и `backend/.env` не коммитим** (creds, `.session`, tdata, пароль БД).

## Тесты

- pytest, стиль как в `backend/tests/` (русские docstring/assert, моки только на границе Telethon).
- Pure-логика (normalize, ingestion, period, bundle) — без сети; SSE-генератор и listener-хендлер —
  через инъекции/фейки; DB-эндпоинты — e2e с реальным Postgres.
- Перед написанием тестов подключай skill `test-pytest`.

## Внешние библиотеки

Telethon, FastAPI, SQLAlchemy, Hermes Agent — перед правкой API сверяйся через Context7/веб
(Telethon: v1.x и v2 несовместимы; Hermes Agent вышел 2026, MCP через `~/.hermes/config.yaml`).

## Документация

`.claude/docs/` ещё не инициализирована. Дизайн — `docs/superpowers/specs/`. Перед значимой
задачей предложи `/docs-init`.
