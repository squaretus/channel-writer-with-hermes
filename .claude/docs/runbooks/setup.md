# Setup / Running the project

Two ways to run: full stack in Docker Compose (as on server), or local dev (Postgres in Docker + backend/frontend natively).

## Prerequisites

1. Copy `.env.example` → `.env` and fill in secrets:
   - `POSTGRES_PASSWORD` — DB password (replace `CHANGE_ME`).
   - `DATABASE_URL` — must match `POSTGRES_*`; host is `db` inside compose (`postgresql+asyncpg://tgchan:...@db:5432/tgchan`). For native backend use `@localhost:5432`.
   - `PERSONAL_TELEGRAM_BOT_TOKEN` и `EDITORIAL_TELEGRAM_BOT_TOKEN` — два разных бота;
     только editorial bot назначается администратором `TG_TARGET_CHANNEL`. Legacy
     `TELEGRAM_BOT_TOKEN` — временный fallback миграции, в новой установке пустой.
   - `ACCOUNT_ID` / `ACCOUNT_LABEL` — Telegram account for listener. `USE_PROXY=false` by default (account proxy expired, risk accepted).
   - `TOOL_SEARCH_MODE=auto` — Hermes native Tool Search (model sees 3 bridges, reads schemas on demand → saves context). `off` = full MCP tool schemas each request.
   - `HERMES_PERSONAL_*` / `HERMES_EDITORIAL_*` — instance-specific state.db, cron и SOUL paths;
     Compose уже задаёт их на двух отдельных volumes.
   - `PERSONAL_MCP_TOKEN`, `EDITORIAL_INTERACTIVE_MCP_TOKEN`, `EDITORIAL_CRON_MCP_TOKEN`,
     `EDITORIAL_DELEGATED_MCP_TOKEN`,
     `EDITORIAL_HERMES_API_KEY`, `SANDBOX_MCP_TOKEN` — независимые random secrets (не `CHANGE_ME`,
     минимум 20). (`SANDBOX_APPROVAL_SECRET` убран — опасные записи гейтит нативный Hermes-confirm.)
   - `EDITORIAL_IMAGE_*` — опциональный base64-only provider иллюстраций. Пустые URL/key дают
     fail-closed image tool, но не ломают текст/source-media pipeline.
   - `SEARXNG_URL` / `CLOAK_CDP_URL` / `SEARXNG_BASE_URL` — research services (compose-network hostnames).
   - `PORT_EXTERNAL` — the only host port exposed (Caddy, bound to `127.0.0.1`; host nginx sits in front).
2. Ollama must run on the host (Hermes/llm-proxy reach it via `host.docker.internal:11434`; backend/hermes containers have `extra_hosts: host.docker.internal:host-gateway`).
3. Account bundles (creds/session/tdata) live in `parse_tg/` (gitignored), mounted into `listener`.

## Full stack in Docker

```bash
docker compose up -d --build      # включая 2 Hermes, 3 MCP surfaces и isolated agent-sandbox
docker compose logs -f            # all services
```

- Production release/deploy contract: deploy is always a clean, up-to-date `master` on the server
  with containers rebuilt from that exact checkout. Feature/fix branches may be used for development
  or emergency inspection, but a release means merge required functionality into `master`, push it,
  switch the server checkout to `master`, pull, then rebuild/recreate containers there.
- Migrations run in a dedicated one-shot `migrate` service (`alembic upgrade head`, `restart: "no"`); `backend`/`mcp`/`worker` wait on it via `service_completed_successfully`, then `backend` runs uvicorn on `:8000`.
- Access via Caddy: `http://127.0.0.1:${PORT_EXTERNAL}` (`/` → frontend, `/api` → backend, SSE-aware).
- `db` has a healthcheck (`pg_isready`); `backend` and `frontend` also have healthchecks; dependents wait for `service_healthy`.
- Editorial MCP/Hermes pin `api.telegram.org:149.154.167.220` for Bot API; personal не имеет
  posting credential.

## Local dev (Postgres in Docker, backend/frontend native)

```bash
docker compose -f compose.yaml -f compose.local-ui.yaml up -d db   # Postgres with host port 5432 exposed
```

Backend (from `backend/`, set `DATABASE_URL` host to `localhost`):

```bash
.venv/bin/alembic upgrade head                   # migrations
.venv/bin/uvicorn app.main:app --reload          # API :8000
.venv/bin/python listener_main.py                # listener (separate process)
.venv/bin/python check_session.py                # verify account session (read-only)
```

Frontend (from `frontend/`):

```bash
npm run dev                                       # admin UI :3000, proxies /api → :8000
npm run build
```

## Common issues

- Live feed hangs in browser but works via curl → SSE gzip-buffered by Next proxy. Fix already in `sse_headers()` (`Cache-Control: no-transform`). See bugs/SSE notes.
- После изменения MCP schema пересоздать соответствующий `hermes-personal` или `hermes-editorial`
  (gateway кэширует `tools/list`).
- Editorial posting не работает → проверить `EDITORIAL_TELEGRAM_BOT_TOKEN`, `TG_TARGET_CHANNEL`,
  enable gate, `TG_AUTOPUBLISH_ENABLED` и назначенный редактору доступный chat-провайдер.
- Ollama unreachable from containers → ensure it listens on host and `host.docker.internal` resolves (extra_hosts host-gateway).

## Where logs / config

- Logs: `docker compose logs -f [service]`.
- Env: single `.env` (`env_file` for every service; no inline `environment:` except searxng self-config).
- Images: `backend/Dockerfile` (shared by migrate/backend/listener/mcp/worker, deps pinned inline), `frontend/Dockerfile` (Next build-time `BACKEND_URL`), `hermes/Dockerfile`, `caddy/Dockerfile`.
</content>
</invoke>
