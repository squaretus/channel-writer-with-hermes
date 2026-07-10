# telegram-channel — платформа «автономный контент-менеджер» (design spec)

Дата: 2026-06-24. Статус: утверждён дизайн, ожидает ревью спеца.

## 1. Цель и видение

Автономный менеджер контента, который сам ведёт Telegram-канал (позже — и Meta Threads):

- Личные TG-аккаунты **онлайн** (персистентные Telethon event-listener'ы, read-only) собирают в реальном времени сообщения из каналов, на которые подписаны, и складывают в БД со статусом `pending`.
- **Hermes Agent** (мозг) по **своему cron** просыпается, берёт накопленные новости через наши MCP-тулы, анализирует каждую на интерес под цель канала, делает web research (родной у Hermes), ранжирует, формирует пост (на MVP — RU; позже RU+EN), постит в TG-канал через бота и обновляет статусы.
- **Админка**: список/добавление/удаление личных аккаунтов; лайв-лента полученных новостей (канал/аккаунт/статус/текст/дата, фильтр по дате); настройка расписания Hermes.

Результат: платформа-оркестратор вокруг Hermes; Hermes — интеллект.

## 2. Ключевые решения

- **Лайв = SSE** (FastAPI `StreamingResponse` + fetch-reader на клиенте), НЕ WebSockets — равняемся на blik (`docs/decisions/live-mode-pull-vs-sse.md`).
- **Оркестрация Hermes = родной cron Hermes.** Наш backend НЕ владеет расписанием; админка редактирует cron Hermes (запись в его конфиг `~/.hermes/…` или headless-прогон Hermes с промптом на изменение расписания). Точный формат cron Hermes уточняется в Срезе 2.
- **Ручки для Hermes — наш MCP-сервер** (`~/.hermes/config.yaml → mcp_servers`, HTTP). Тулы: `get_pending`, `set_status`, `tg_post` (Срез 2).
- **n8n удалён полностью.** Не используется.
- **Прокси — опциональный.** Купленный аккаунт: socks5-прокси из бандла протух; пользователь сознательно выбрал коннект **без прокси** (принял риск бана, есть запасной аккаунт). Проверено — сессия жива. В коде инвариант «через прокси, если задан, без silent-fallback» сохраняем; no-proxy — явная конфигурация, не молчаливый фолбэк.

## 3. Стек (равняется на ../blik/blik-server)

- **Backend:** Python 3.12 · FastAPI · SQLAlchemy 2 async + asyncpg · PostgreSQL 16 · Alembic (async) · Poetry. **Procrastinate** (очередь на Postgres, без Redis) — для дискретных фоновых задач; в Срезе 1 НЕ используется (listener — персистентный asyncio-сервис, а не джоба).
- **Frontend:** Next.js 15 (App Router) + React 19 + TS · Tailwind v4 + shadcn · state = React Context + `useState`/`localStorage` (без Redux).
- **Лайв:** SSE-стрим (`text/event-stream`, дедуп по ts, heartbeat), клиент — `fetch` + reader + экспоненциальный backoff, гейт по `visibilityState`.
- **Фильтр даты:** единый query-параметр `period` — пресет (`1h,24h,7d,…`) или JSON `[startISO,endISO]`.
- **Граница системы — только Telethon** (в отдельном модуле). Остальная логика чистая и тестируется без сети.

## 4. Архитектура (все срезы)

```
┌─────────────── наша платформа ───────────────┐        ┌──────── Hermes Agent ────────┐
 Listener pool (Telethon per-account, proxy?, event-driven, read-only)
      │  NewMessage → нормализация → INSERT message(status=pending)
      ▼                                        └──► SSE publisher ──► админка (лайв-лента)
 PostgreSQL: accounts | messages | posts | settings
      ▲                                                          родной cron Hermes
 FastAPI admin API: accounts CRUD, messages(+period), SSE stream,   │ по расписанию
   settings/schedule (правит cron Hermes)                          ▼
 MCP-сервер (HTTP): get_pending / set_status / tg_post  ◄──── Hermes: web research → анализ →
                                                          ранжир → пост → вызывает наши тулы
 Posting executor: TG-бот (медиа + инлайн-ссылки)
└───────────────────────────────────────────────┘        └──────────────────────────────┘
Next.js админка: Аккаунты | Лайв-лента (SSE + period) | Расписание/цель канала
```

Модель Hermes — локальный LLM через свой OpenAI-совместимый endpoint (`hermes model`), либо любой другой OpenAI-совместимый.

## 5. Модель данных (PostgreSQL, UUIDv7 PK — новый проект)

> Новый проект с чистого листа → PK = **UUIDv7** (глобальное правило). Тип FK совпадает.
> Postgres 16 (≤17) не имеет нативной `uuidv7()` → генерим на стороне приложения (пакет `uuid6`/`uuid_utils`) либо расширение `pg_uuidv7`. Зафиксировать в `decisions/` при реализации.

- **accounts** `(id uuid pk, label, session_ref, proxy jsonb?, status enum[online|offline|error], last_error, added_at, updated_at)`
- **messages** `(id uuid pk, account_id fk, channel_key, channel_title, text, media jsonb, url, received_at, status enum[pending|analyzed|rejected|posted], hash unique, created_at)`
- **posts** `(id uuid pk, message_id fk?, lang, text, media jsonb, target, external_id, status, posted_at)` — Срез 2
- **settings** `(id uuid pk, channel_goal, bot_token(secret), target_channel, hermes_schedule, live_enabled, updated_at)` — часть в Срезе 2

`hash = sha1(norm(title)+'|'+norm(url))` (переиспользуем `reader/app/normalize.py`).

## 6. Срез 1 — фундамент + видимость (scope этого спеца)

Цель: 1 аккаунт онлайн → входящие копятся в Postgres → админка показывает лайв-ленту с фильтром. **Без Hermes, без постинга, без MCP.**

### Компоненты и границы

- **`telegram/listener.py`** (граница = Telethon): персистентный клиент на аккаунт, `events.NewMessage()`, read-only. На событие: канал из события → `ingest`. Резолв каналов кешируется; при разрыве — bounded reconnect. Переиспользует `reader/app/bundle.py`, `telegram_reader.py`, `normalize.py`.
- **`services/ingestion.py`** (чистая): event → нормализованный `message` (общая схема), дедуп по `hash`, запись через репозиторий. Тестируется с фейковым event.
- **`services/sse.py`**: in-process pub/sub → при новом сообщении публикует кадр подписчикам SSE.
- **`api/v1/admin_accounts.py`**: `GET /accounts` (список + online-статус), `POST /accounts` (регистрация по пути к существующему бандлу `parse_tg/`), `DELETE /accounts/{id}`. Богатый onboarding (загрузка сессии/tdata из папки через UI, прокси на аккаунт) — Срез 3.
- **`api/v1/admin_messages.py`**: `GET /messages?period=…&account_id=&status=` (list + фильтр), `GET /messages/stream` (SSE, дедуп по `received_at`/id, heartbeat, лимит жизни/конкурентности как в blik).
- **`models/`, `schemas/`, `services/`, `dependencies/`** — конвенции blik (роутеры `me_*`/`admin_*`, логика в services).
- **Frontend**: страница **Аккаунты** (список + статус, add/remove), страница **Лайв-лента** (таблица канал/аккаунт/статус/текст/дата; фильтр `period` через `TimeRangePicker`-подобный; live-тумблер → SSE-подписка `use-…-stream.ts`-паттерн, backoff, persist в localStorage).
- **Инфра**: `compose.yml` + override (dev/prod) — сервисы `db` (Postgres), `web` (FastAPI), `listener` (персистентный asyncio-сервис менеджера listener'ов — долгоживущие коннекты, не Procrastinate), `frontend`; Alembic-миграции; Poetry.

### Как аккаунт становится «онлайн»

Listener стартует клиента (через прокси если валиден, иначе — явный no-proxy по конфигу), `connect()`, регистрирует `NewMessage`-хендлер. `status=online`, пока клиент подключён; ошибки → `status=error, last_error`.

### Тесты (стиль blik/reader: русские docstring/assert, моки только на границе Telethon)

- `ingestion`: event → message-схема, дедуп по hash (pure).
- `messages` service: парсинг `period` (пресет и JSON-range), фильтрация.
- SSE: формат кадра `event: message\ndata: {…}\n\n`, heartbeat, дедуп.
- `listener` handler: фейковый event → запись в фейковый репозиторий (без сети).

### Вне scope Среза 1

Hermes, MCP-тулы, scheduler, постинг, Threads, мультиязык, мультиаккаунт-UI (модель данных уже мультиаккаунт-ready).

## 7. Дорожная карта срезов

- **Срез 0** — прокси (обойдён: коннект без прокси, риск принят).
- **Срез 1** — фундамент + лайв-лента (этот спец).
- **Срез 2** — MCP-сервер (`get_pending`/`set_status`/`tg_post`) + подключение Hermes + его cron + постинг в 1 TG-канал + настройка расписания/цели из админки = автономная петля (MVP, Telegram-only).
- **Срез 3** — мультиаккаунт: onboarding сессий из папки, прокси на аккаунт, управление пулом.
- **Срез 4** — Threads + мультиязычный EN-пост.

Каждый срез — свой spec → plan → реализация.

## 8. Риски и открытые вопросы

- Формат/расположение cron Hermes (для правки из админки) — уточнить в Срезе 2 по первоисточнику.
- Устойчивость listener'а: reconnect, `FloodWait`, дубли на стыках — bounded backfill, дедуп по hash.
- Медиа: в Срезе 1 храним метаданные/ссылки; скачивание/перезаливка — в Срезе 2 (постинг).
- Ban-риск аккаунта без прокси сохраняется (принят пользователем).
- Секреты (`parse_tg/`, bot token) — не в гит, в env/секретах.
```
