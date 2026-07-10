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
