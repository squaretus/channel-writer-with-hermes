# Server debugging

Common procedures for diagnosing the Docker Compose stack on the server (db, backend, listener,
mcp, hermes, worker, qdrant, frontend, caddy, searxng, cloak). Run from the project root where
`compose.yaml` lives.

## Steps

### 1. Read service logs
```bash
docker compose logs -f <service>        # backend | listener | mcp | hermes | worker | qdrant | frontend | caddy | db | searxng | cloak
docker compose logs -f                  # all services at once
```

### 2. Inspect LLM-proxy routing (backend)
The proxy logs the tool set and candidate chain of every request.
```bash
docker compose logs backend | grep '\[proxy\]'   # msgs=… tools=… — what was sent to the provider
```
In chat mode Hermes sends tools prefixed `mcp__tgchan__<name>`. Use these lines to confirm the
provider actually saw the expected tools (Groq validates names strictly).

### 3. Read Hermes chat/session DB (state.db)
`sqlite3` CLI is NOT installed in the containers — use python3 stdlib, read-only. The DB lives on
the shared volume `tgchan_hermes_state` (`HERMES_STATE_DB=/hermes-state/state.db`).
```bash
docker compose exec backend python3 -c \
  "import sqlite3; c=sqlite3.connect('file:/hermes-state/state.db?mode=ro', uri=True); \
   [print(r) for r in c.execute('SELECT name FROM sqlite_master WHERE type=\"table\"')]"
```
Same access pattern as `services/hermes_chat.py` (`file:…?mode=ro` + `query_only`). If the file is
missing or the schema drifted (Hermes-internal, 0.18), reads degrade to `unavailable`, not a crash.

### 4. Check posts / messages in Postgres
```bash
docker compose exec db psql -U tgchan -d tgchan
# e.g.
#   SELECT id, status, summary, external_id, posted_at FROM posts ORDER BY posted_at DESC LIMIT 20;
#   SELECT id, status, source_type, hash FROM messages ORDER BY created_at DESC LIMIT 20;
#   SELECT * FROM post_sources;                    -- has_many sources of a post
```

### 5. After rebuilding mcp — restart hermes
Rebuilding the `mcp` image WITHOUT restarting `hermes` leaves the gateway holding a stale
`tools/list` cache. On a changed tool result shape this yields
`Tool X has an output schema but did not return structured content` on every call until restart.
```bash
docker compose up -d --build mcp
docker compose restart hermes           # gateway reconnects and refreshes tool defs
```

### 6. Toggle Tool Search (context budget)
`TOOL_SEARCH_MODE` in `.env` controls whether the model sees three bridges
(`tool_search`/`tool_describe`/`tool_call`) instead of full MCP tool schemas. Entrypoint writes it
into `config.yaml` at start, so apply changes by recreating the container.
```bash
# edit TOOL_SEARCH_MODE=on|off in .env, then:
docker compose up -d hermes
```

## Common issues

- **SSE live feed hangs in the browser** (but `curl` works). Next.js proxy (`next start`,
  `compress:true`) gzips and BUFFERS the event-stream. The SSE response MUST carry
  `Cache-Control: no-transform` (`services/sse.py::sse_headers()`). Diagnose through a browser with
  `Accept-Encoding: gzip`, not with curl (curl without gzip masks the bug).
- **`Tool X has an output schema but did not return structured content`** on every Hermes call —
  stale `tools/list` cache after an mcp rebuild. Fix: `docker compose restart hermes` (step 5).
- **Provider rejects tool names / routing looks wrong** — grep `[proxy]` lines (step 2); Hermes
  chat mode uses `mcp__tgchan__<name>` prefixes.
- **Bot posting fails from mcp** — `api.telegram.org` is DNS-blocked in RU; it is pinned to
  `149.154.167.220` via `extra_hosts` in `compose.yaml` (mcp and hermes). Check that mapping.
- **Ollama provider unreachable from backend** — reached via `host.docker.internal` (compose
  `extra_hosts: host-gateway` on backend/hermes).

## Where logs / metrics
- Container logs: `docker compose logs -f <service>`.
- LLM proxy routing/errors: `[proxy]` lines in `backend` logs.
- LLM usage dashboard: frontend `/usage` (`llm_usage` table; error bodies stored on failures only).
- Hermes chat & cron runs: frontend `/chat` and `/cron` (read from `state.db` / `cron/jobs.json` on
  the `tgchan_hermes_state` volume).
