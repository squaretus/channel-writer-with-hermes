# telegram-channel

Автономный контент-менеджер Telegram-канала: личные TG-аккаунты (Telethon, read-only) собирают
новости из подписанных каналов → Hermes Agent ресёрчит в вебе и постит в канал ботом; админка на Next.js.

## Стек

- **backend** — Python 3.12 · FastAPI · SQLAlchemy 2 async + asyncpg · PostgreSQL · Alembic · Poetry · Telethon
- **listener** — отдельный процесс `listener_main.py` (персистентные Telethon-listener'ы, read-only)
- **mcp** — FastMCP-сервер (ручки для Hermes поверх Postgres)
- **frontend** — Next.js 15 · React 19 · Tailwind v4 (shadcn) · SSE-лайв
- **hermes** — Hermes Agent (LLM-оркестратор) с навыками и родным cron; модель — через свой LLM-прокси
- **research** — SearXNG (self-hosted метапоиск) + CloakBrowser (стелс-Chromium, фетчер `read_url`)
- **caddy** — reverse-proxy (`/` → фронт, `/api` → бэк, SSE)
- **деплой** — Docker Compose

## Запуск

Два самодостаточных compose-файла (prod НЕ мержится с базой — запускается одним `-f`):

```bash
# DEV — bind-mount исходников, hot-reload (uvicorn --reload, next dev):
docker compose up -d --build
docker compose logs -f

# PROD — единственная команда: собрать/поднять стек + health-check backend и сессии listener'а
# (образы без source-mount'ов, restart: always, standalone-фронт):
./scripts/deploy-production.sh

# только Postgres (для нативного запуска backend/frontend с хоста):
docker compose up -d db
```

Миграции в обоих режимах накатывает one-shot сервис `migrate` (`alembic upgrade head`),
backend/mcp/worker стартуют после его успешного завершения.
