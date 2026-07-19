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

### Hermes editorial pipeline (hourly)
1. Отдельный `hermes-editorial` запускает `tgchan-pipeline` каждый час на `custom/editorial`.
2. Proxy распознаёт alias `custom/editorial`, выбирает только назначенные редактору providers и
   выполняет quota-aware failover. Пустая доступная цепочка заканчивает slot без публикации.
3. Cron видит только physical `editorial-cron` MCP: wide `editorial_feed` → research
   `web_search/read_url` → optional one-shot image receipt → guarded publish или explicit finish.
4. Единственный контент-блок — event dedup (`clear|duplicate`); `run_id` лишь записывает проход
   (закрытый не блокирует, 0037 сняла UNIQUE — один пост в час держит cron). Источников 1..N; evidence,
   два домена, стиль-линт и лимиты попыток убраны. Rails не выбирают тему/ракурс/стиль.
5. Канал автономный — `publish_researched_post` публикует сразу, без draft/approval. Owner-facing
   правка — `edit_post`/admin `PATCH` уже опубликованного поста, а не pre-publish одобрение.
6. `hermes-personal` решает общие задачи, наблюдает/ставит на паузу/делегирует `research|task`
   на физически non-publishing API surface и по точной просьбе владельца использует те же guarded
   editorial tools напрямую. Raw bot/API credentials в personal LLM container не попадают.

### Hermes state (read by backend)
- `tgchan_hermes_personal_state` и `tgchan_hermes_editorial_state` содержат независимые полные homes:
  state.db, SOUL, cron/tasks, memory, sessions и persistent skills.
- Backend монтирует оба и всегда принимает explicit `instance` для chat/SOUL/skills; cron page
  намеренно editorial-only. SOUL пишется атомарно, learned skills отображаются по provenance/hash.
- Workspace — третий отдельный volume через non-root control plane + networkless runner; agent homes,
  secrets, Postgres и Docker socket туда не монтируются.

### LLM usage accounting
- Every proxied request → row in `llm_usage` (`services/llm_usage.py`, migration 0013). Stream usage parsed from SSE tail and recorded by a BACKGROUND task (`_record_usage_bg`) — awaiting in the generator's finally lost rows to `CancelledError` on StreamingResponse teardown. Full request/response bodies stored only on error (migration 0017).
- `GET /admin/llm-usage` (`api/v1/admin_usage.py`) → `/usage` dashboard (token/request timeline + recent requests + per-row detail).
