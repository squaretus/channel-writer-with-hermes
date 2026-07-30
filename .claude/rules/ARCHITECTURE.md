# Архитектура — telegram-channel

## Стек

- **backend**: Python 3.12, FastAPI, SQLAlchemy 2 async + asyncpg, PostgreSQL 16, Alembic, Poetry,
  Telethon (`>=1.36,<2`, user-session, read-only), imap-tools (почта, только чтение),
  httpx, feedparser, trafilatura, Playwright.
- **Фоновые задачи**: Procrastinate 3 (Postgres-очередь, сервис `worker`); listener — отдельный процесс.
- **Вектора**: Qdrant (`qdrant-client`), RAG-поиск/дедуп по заголовкам новостей и title+summary постов; ilike-фолбэк без падений.
- **frontend**: Next.js 15 + React 19 + Tailwind v4 (shadcn/OriginUI), Recharts 3. Лайв — SSE.
- **Агент**: Hermes Agent `v2026.6.5` / commit `3c231eb…` (свой pinned образ) + Ollama на хосте; наши ручки — MCP-сервер (FastMCP,
  streamable-http :9000); LLM — через свой OpenAI-совместимый прокси. n8n не используется.
- **Деплой**: Docker Compose — db, migrate, backend, listener, worker, qdrant, frontend, caddy,
  searxng, cloak; `hermes-personal` + `hermes-editorial`; MCP `personal`, `personal-mail`,
  `editorial-interactive`, `editorial-cron`. MCP-профили поднимаются явным uvicorn
  (`app.mcp.asgi:app`) и имеют `/healthz`; `hermes-*` ждут `service_healthy`.
  Секреты передаются service-by-service, а не общим env во все агентские контейнеры: `env_file: .env`
  получают только неагентские сервисы (db, migrate, backend, listener, worker, frontend, searxng),
  а `mcp-*`/`hermes-*` — точечный `environment:` с маппингом из тех же `.env`-переменных. Это
  единственное исключение из правила «конфиг только через `.env`» (детали — в AGENTS.md).

## Команды запуска

```bash
docker compose up -d --build                     # весь стек (как на сервере)
docker compose -f compose.yaml -f compose.local-ui.yaml up -d db   # Postgres с портом наружу
docker compose logs -f                           # логи всех частей
# backend (из backend/)
.venv/bin/alembic upgrade head                   # миграции
.venv/bin/uvicorn app.main:app --reload          # API :8000
.venv/bin/python listener_main.py                # listener
.venv/bin/python check_session.py                # проверка сессии аккаунта (read-only)
# frontend (из frontend/)
npm run dev                                      # админка :3000
```

## Дерево верхнего уровня

```
telegram-channel/
├── compose.yaml              # весь стек (+ compose.override.production.yaml, compose.local-ui.yaml)
├── .env / .env.example       # переменные и порты
├── parse_tg/                 # бандлы аккаунтов (creds/session/tdata) — В GITIGNORE
├── backend/
│   ├── app/                  # main, config, models, schemas, services, api/v1, telegram/, mail/, mcp/, tasks/
│   ├── alembic/              # async-миграции
│   ├── listener_main.py      # процесс listener'ов
│   ├── mcp_main.py           # вход MCP-сервера (реестр и тулы — в app/mcp/)
│   └── Dockerfile            # общий образ backend/listener/mcp/worker
├── hermes/                   # общий pinned image двух инстансов, SOUL/config/manifests/skills
│   ├── capabilities/         # declarative MCP read/write capabilities
│   ├── autonomous_jobs/      # explicit context/capabilities/slot/finish
│   └── evals/                # executable YAML cases + JSON traces; hard violation → exit 1
├── frontend/                 # Next.js админка (src/app, src/components, src/lib) + Dockerfile
├── caddy/                    # reverse-proxy: / → фронт, /api → бэк (SSE)
├── searxng/                  # конфиг self-hosted метапоиска
└── docs/superpowers/         # дизайн-планы/спеки (в .gitignore)
```

## Модули

Детали — в `.claude/docs/modules/<slug>.md`; потоки данных — в `.claude/docs/overview.md`.

- **backend-api** (`.claude/docs/modules/backend-api.md`) — FastAPI: аккаунты, сообщения + SSE,
  посты, фиды, статусы новостей; сервисы в `app/services/*`, граница Telethon — `app/telegram/`.
- **listener** (`.claude/docs/modules/listener.md`) — персистентные Telethon-listener'ы, reconcile,
  ретраи/ручной reconnect; пишут входящие в Postgres.
- **rss-sources** (`.claude/docs/modules/rss-sources.md`) — RSS/веб-источники: поллер → нормализация →
  та же таблица `messages` (единая лента с TG).
- **archiver** (`.claude/docs/modules/archiver.md`) — уводит старые `pending` в `archived`
  (свежая лента чистая, старьё — для ретро-постов).
- **editorial-rails** (`.claude/docs/modules/editorial-rails.md`) — границы автономного редактора:
  event-дедуп (тот же инфоповод, НЕ та же тема), «один пост за проход» (`editorial_runs`),
  `editorial_feed` (широкая лента с представительством источников). Тему и стиль решает агент.
- **research** (`.claude/docs/modules/research.md`) — ресёрч своими тулами: `web_search` (SearXNG) +
  `read_url` (CloakBrowser → trafilatura, httpx-фолбэк); нативный web-тулсет Hermes отключён.
- **mcp** (`.claude/docs/modules/mcp.md`) — один код, отдельные physical profiles и bearer tokens;
  клиентский include не считается security boundary.
- **persona** (`.claude/docs/modules/persona.md`) — самоправка SOUL.md (файл на общем томе),
  версии/откат, правят и владелец (веб), и агент (MCP).
- **hermes** (`.claude/docs/modules/hermes.md`) — два физических агента с разными bots, полными
  persistent homes, SOUL/memory/skills/tasks; personal наблюдает editor через supervisory MCP;
  repo-managed editorial skills включают официальный `humanizer` для финального прохода статей.
- **llm-proxy** (`.claude/docs/modules/llm-proxy.md`) — мультипровайдерный OpenAI-совместимый прокси:
  реестр типов, quota-aware failover, авто-ретрай, учёт `llm_usage`, категории chat/embedding/speech.
- **admin-chat** (`.claude/docs/modules/admin-chat.md`) — переписка с ботом: читается напрямую из
  SQLite `state.db` Hermes (read-only, общий том), без копии в Postgres.
- **cron-view** (`.claude/docs/modules/cron-view.md`) — экран «Расписание»: read-only чтение
  `jobs.json`; мутациями владеет нативный `cronjob`-тул Hermes.
- **indexing** (`.claude/docs/modules/indexing.md`) — RAG-векторизация (title-only) в Qdrant:
  Procrastinate-периодик, `indexed_by`, гибрид-поиск, экран «Индексация».
- **agent-console** (`.claude/docs/modules/agent-console.md`) — агент как основная сущность
  админки: один экран на агента (персона, инструменты, навыки, расписание) + владельческие
  гранты тулов по режимам. Гранты умеют только СУЖАТЬ потолок из `profiles.py`.
- **mail-intelligence** (`.claude/docs/modules/mail-intelligence.md`) — почта как гигиена ящиков
  и попутно память: read-only IMAP (EXAMINE + BODY.PEEK), реестр потоков с устойчивыми
  решениями, недельный проход агента без исходящего канала, отписку делает владелец.
- **frontend-admin** (`.claude/docs/modules/frontend-admin.md`) — Next.js админка: лента, аккаунты,
  источники, почта, публикации, агенты, провайдеры, использование, чат, расписание, индексация.

## Первичные ключи

Проект **на UUID** (с чистого листа): все `id` (PK и FK) — **UUIDv7** (`uuid6.uuid7`, app-side,
Postgres 16 не имеет нативной `uuidv7()`). Integer PK запрещены.

### Базовый образ

Отсутствует — проект не использует пред-собранный base image для кэша зависимостей.
