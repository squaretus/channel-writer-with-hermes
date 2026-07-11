# System Overview

## Data Flows

<!-- generated, verify -->

### News ingestion (TG + RSS → single feed)
1. Telethon listener (read-only, `app/telegram/listener.py`, process `listener_main.py`) — on `NewMessage`/`Album` from subscribed channels → `on_message`.
2. RSS poller (`app/rss_poller.py`, started in backend `lifespan`, interval `settings.rss_poll_interval`) — httpx fetch → feedparser → pure `services/rss.py` normalize; article image downloaded to `media_dir`.
3. Both write to the SAME table `messages` (`status=pending`; RSS: `source_type='rss'`, `account_id=NULL`) via `messages_svc.save_message`.
4. Dedup is centralized: `content_hash(title, url)` (`app/telegram/normalize.py`) + UNIQUE on `messages.hash` + `INSERT … ON CONFLICT DO NOTHING`. UUIDv7 id set explicitly (core-insert bypasses ORM default).

### Live feed (SSE)
1. Backend SSE endpoint (`admin_messages.py`) streams via `services/sse.py::message_event_stream` — polls DB by `id` cursor (`fetch_since`), emits `message`/`keepalive` frames.
2. CRITICAL: `sse_headers()` sets `Cache-Control: no-cache, no-transform` + `X-Accel-Buffering: no` — otherwise Next.js/nginx gzip buffers the event-stream and the browser feed hangs.
3. Next.js proxy (`/api` → backend) → client fetch-reader with backoff. Server-side filters `?status=&channel=`; client predicate gates live inserts.

### Archival
- `app/archiver.py::run_archiver` (backend `lifespan`, every 3600s) → `messages_svc.archive_stale`: `pending` older than `settings.pending_max_age_days` (14) → `archived` (not deleted). Keeps fresh feed clean (`get_pending`), old items reserved for retro posts (`get_archive`).

### Hermes content pipeline (cron every 3h)
1. Hermes gateway cron job `tgchan-pipeline` runs (`hermes cron run`, prompt `pipeline-prompt.txt`).
2. Model calls go to backend `/llmproxy/v1/chat/completions` (`app/llm_proxy.py`) → quota-aware failover across `llm_providers` (`services/llm_providers.ordered_candidates`), per-provider request shaping (`services/llm_adapt`), SSE passthrough.
3. Tools via MCP server (`mcp_main.py`, streamable-http :9000): `get_pending` (fresh + `now`/`age_days`) → `web_search` (SearXNG service) → `read_url` (CloakBrowser CDP, trafilatura extractor, httpx fallback).
4. `save_draft` — creates `posts.status='draft'` (clean channel text via `strip_for_channel`) and the PLATFORM sends the preview to owner's DM (`_notify_owner_draft`). IDEMPOTENT: `find_recent_duplicate_draft` returns the existing draft instead of double-posting a preview.
5. Owner replies "ok" → `approve_draft(draft_id)` → `publish` posts the SAVED text to the channel via bot (`bot.send_post`), marks source news `posted`, records `post_sources`.
6. Retro pipeline `tgchan-retro` (every 24h, `retro-prompt.txt`) — same path but from `get_archive`; posts only when `web_search` confirms a fresh update of the old topic.

### Hermes shared state (read by backend)
- Shared volume `tgchan_hermes_state` holds `state.db` (chat/sessions), `cron/jobs.json` (schedule), `SOUL.md` (persona); symlinked from `~/.hermes/…` by `hermes/entrypoint.sh`.
- Backend reads them read-only: `services/hermes_chat.py` (admin-chat, `sqlite3` `mode=ro`), `services/hermes_cron.py` (cron-view, plain JSON), `services/soul.py` (persona — also WRITES SOUL.md atomically temp+rename; volume mounted rw in mcp for `edit_soul`).

### LLM usage accounting
- Every proxied request → row in `llm_usage` (`services/llm_usage.py`, migration 0013). Stream usage parsed from SSE tail and recorded by a BACKGROUND task (`_record_usage_bg`) — awaiting in the generator's finally lost rows to `CancelledError` on StreamingResponse teardown. Full request/response bodies stored only on error (migration 0017).
- `GET /admin/llm-usage` (`api/v1/admin_usage.py`) → `/usage` dashboard (token/request timeline + recent requests + per-row detail).
