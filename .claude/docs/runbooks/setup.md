# Setup / Running the project

Two ways to run: full stack in Docker Compose (as on server), or local dev (Postgres in Docker + backend/frontend natively).

## Prerequisites

1. Copy `.env.example` → `.env` and fill in secrets:
   - `POSTGRES_PASSWORD` — DB password (replace `CHANGE_ME`).
   - `DATABASE_URL` — must match `POSTGRES_*`; host is `db` inside compose (`postgresql+asyncpg://tgchan:...@db:5432/tgchan`). For native backend use `@localhost:5432`.
   - `TELEGRAM_BOT_TOKEN` / `TG_TARGET_CHANNEL` — bot posting (Slice 2). Empty → `tg_post` is a safe no-op. Bot must be channel admin. (Token shares the name Hermes reads — `config.py` field `tg_bot_token`, `validation_alias="TELEGRAM_BOT_TOKEN"`.)
   - `ACCOUNT_ID` / `ACCOUNT_LABEL` — Telegram account for listener. `USE_PROXY=false` by default (account proxy expired, risk accepted).
   - `TOOL_SEARCH_MODE=auto` — Hermes native Tool Search (model sees 3 bridges, reads schemas on demand → saves context). `off` = full MCP tool schemas each request.
   - `HERMES_STATE_DB` / `HERMES_CRON_DIR` / `HERMES_SOUL_PATH` — paths on shared volume `tgchan_hermes_state` (state.db chat, cron jobs.json, SOUL.md persona).
   - `SEARXNG_URL` / `CLOAK_CDP_URL` / `SEARXNG_BASE_URL` — research services (compose-network hostnames).
   - `PORT_EXTERNAL` — the only host port exposed (Caddy, bound to `127.0.0.1`; host nginx sits in front).
2. Ollama must run on the host (Hermes/llm-proxy reach it via `host.docker.internal:11434`; backend/hermes containers have `extra_hosts: host.docker.internal:host-gateway`).
3. Account bundles (creds/session/tdata) live in `parse_tg/` (gitignored), mounted into `listener`.

## Full stack in Docker

```bash
docker compose up -d --build      # db + migrate + backend + listener + mcp + worker + qdrant + hermes + frontend + caddy + searxng + cloak
docker compose logs -f            # all services
```

- Migrations run in a dedicated one-shot `migrate` service (`alembic upgrade head`, `restart: "no"`); `backend`/`mcp`/`worker` wait on it via `service_completed_successfully`, then `backend` runs uvicorn on `:8000`.
- Access via Caddy: `http://127.0.0.1:${PORT_EXTERNAL}` (`/` → frontend, `/api` → backend, SSE-aware).
- `db` has a healthcheck (`pg_isready`); `backend` and `frontend` also have healthchecks; dependents wait for `service_healthy`.
- `mcp` pins `api.telegram.org:149.154.167.220` (Bot API DNS-blocked in RU) for real posting from `publish`.

## Local dev (Postgres in Docker, backend/frontend native)

```bash
docker compose up -d db           # Postgres only
```

Backend (from `backend/`, set `DATABASE_URL` host to `localhost`):

```bash
.venv/bin/alembic upgrade head                   # migrations
.venv/bin/uvicorn app.main:app --reload          # API :8000
.venv/bin/python listener_main.py                # listener (separate process)
.venv/bin/python check_session.py                # verify account session (read-only)
.venv/bin/python -m pytest -q                    # tests
```

Frontend (from `frontend/`):

```bash
npm run dev                                       # admin UI :3000, proxies /api → :8000
npm run build
```

## Common issues

- Live feed hangs in browser but works via curl → SSE gzip-buffered by Next proxy. Fix already in `sse_headers()` (`Cache-Control: no-transform`). See bugs/SSE notes.
- After rebuilding `mcp` → `docker compose restart hermes` (gateway caches tools/list; stale schemas cause "output schema but did not return structured content").
- Bot posting no-op → `TELEGRAM_BOT_TOKEN`/`TG_TARGET_CHANNEL` empty in `.env`.
- Ollama unreachable from containers → ensure it listens on host and `host.docker.internal` resolves (extra_hosts host-gateway).

## Where logs / config

- Logs: `docker compose logs -f [service]`.
- Env: single `.env` (`env_file` for every service; no inline `environment:` except searxng self-config).
- Images: `backend/Dockerfile` (shared by migrate/backend/listener/mcp/worker, deps pinned inline), `frontend/Dockerfile` (Next build-time `BACKEND_URL`), `hermes/Dockerfile`, `caddy/Dockerfile`.
</content>
</invoke>
