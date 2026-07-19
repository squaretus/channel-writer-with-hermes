# backend-api

## Purpose
FastAPI admin surface for the pipeline: accounts (onboarding from parse_tg bundles), the
messages feed (server-side filters + SSE live stream), posts (full delete + text edit), and RSS
feed CRUD. Business rules (status transitions, delete guards, text/url validation) live in
`app/services/*` and pydantic schemas; the frontend only renders and shows 409/422 as toasts.
Telethon is never imported here — the only network boundary is `app/telegram/` (used indirectly
via `bot` for channel edits/deletes).

## Key files
- `backend/app/api/v1/router.py` (mounts all `/api/v1/admin/*` routers, incl. `admin_indexing` — see modules/indexing.md)
- `backend/app/api/v1/admin_accounts.py`
- `backend/app/api/v1/admin_messages.py` (list + `/channels` + PATCH status + DELETE + SSE `/stream`)
- `backend/app/api/v1/admin_posts.py`
- `backend/app/api/v1/admin_feeds.py`
- `backend/app/services/messages.py` (`MANUAL_TRANSITIONS`, `apply_manual_status`, `save_message`)
- `backend/app/services/post_actions.py` (`validate_post_text`, `hard_delete_post`, `edit_posted_text`)
- `backend/app/services/onboarding.py` (bundle parsing/storage, no network)
- `backend/app/services/accounts.py`, `backend/app/services/feeds.py`
- `backend/app/services/sse.py` (`message_event_stream`, `sse_headers`)
- `backend/app/schemas/{message,feed,post,account}.py`

## Entry points
- `GET  /admin/accounts` → `list[AccountOut]`
- `POST /admin/accounts` (JSON `AccountCreate`) → 201
- `POST /admin/accounts/upload` (multipart bundle: creds + session [+ tdata/pyrogram]) → 201; 400 bad bundle, 409 duplicate ref
- `DELETE /admin/accounts/{account_id}` → 404 if missing
- `POST /admin/accounts/{account_id}/reconnect` → `AccountOut` (manual listener reconnect)
- `GET  /admin/messages?period=&account_id=&status=&channel=&limit=` → `list[MessageOut]`; `status`/`channel` are repeatable (`?status=pending&status=rejected`); 422 on bad status/period
- `GET  /admin/messages/channels` → filter options (distinct `channel_key` from the whole table)
- `PATCH /admin/messages/{message_id}` (`MessageStatusUpdate`) → 422 forbidden transition, 404 missing
- `DELETE /admin/messages/{message_id}` → 409 if source of a post, 404 missing
- `GET  /admin/messages/stream?after=` → `text/event-stream` (SSE); 429 when over `sse_max_concurrent`
- `GET  /admin/posts?status=&limit=` / `DELETE /admin/posts/{id}` (full delete) / `PATCH /admin/posts/{id}` (`PostTextUpdate`)
- `GET  /admin/feeds?q=` / `POST` / `PATCH /{id}` / `DELETE /{id}` (204)

## Dependencies
- Service: `app/services/{messages,post_actions,onboarding,accounts,feeds,posts}`; `app/mcp/helpers` (post url/layout/preview — imported locally to avoid `app.mcp` import cycle)
- DB: `messages`, `accounts`, `posts`, `post_sources`, `feeds` (async SQLAlchemy + asyncpg)
- External API: Telegram Bot API via `app/telegram/bot` (only for post edit/delete in channel)
- Filesystem: `settings.bundles_dir` (uploaded bundles), `settings.media_dir` (message media)

## Side effects
<!-- generated, verify -->
- DB writes to: `accounts` (create/delete/status), `messages` (insert `ON CONFLICT(hash) DO NOTHING`, status flips, delete), `posts`/`post_sources` (delete cascade, text edit), `feeds` (CRUD)
- Filesystem: `store_bundle` writes creds/session/extras under `<bundles_dir>/<ref>/`; `delete_account` removes the bundle dir only if inside `bundles_dir` (seeded `/parse_tg` account is spared); `delete_message` best-effort `rmtree` of downloaded media
- External calls: `hard_delete_post`/`edit_posted_text` call the bot to delete/edit channel messages (best-effort; warnings on failure); `upload_image_public` re-uploads local image on posted-post edit (uguu link expires)
- No async jobs enqueued here; SSE stream polls DB by cursor (`_active_streams` in-process counter caps concurrency)

## Invariants / assumptions
<!-- generated, verify -->
- Message statuses: `pending | posted | rejected | archived` (`VALID_STATUSES`). `posted` is set only by the system (`publish_researched_post` via `set_message_status`); manual `→ posted` is rejected. `apply_manual_status` enforces `MANUAL_TRANSITIONS`; same-status is an idempotent no-op.
- `MANUAL_TRANSITIONS` in `services/messages.py` is the single source of truth mirrored by the frontend `StatusSelect` menu.
- Deleting a message that is a post source is forbidden (409) — otherwise FK CASCADE would silently detach it; delete the post first (its sources return to `pending`).
- `save_message` sets `id=uuid7()` explicitly because core-insert bypasses the ORM default; dedup is centralized on `messages.hash` UNIQUE.
- Post text edit allowed only for `posted` (else 409; drafts no longer exist — channel is autonomous); `validate_post_text` measures the channel-bound text (`strip_for_channel`) and rejects empty / >4096 / (photo+caption) >1024 before hitting the bot.
- `posted` text edit writes to the channel first; on bot failure raises → 502 and DB is left untouched.
- SSE responses MUST carry `Cache-Control: no-transform` (+`X-Accel-Buffering: no`) or the Next.js/nginx compressor buffers the event-stream and the feed hangs in the browser.
- Onboarding is structural-only (no network): valid creds JSON with `app_id`/`app_hash`, session file must be a SQLite blob; listener sets online status on connect.

## Failure hotspots
<!-- generated, verify -->
- SSE buffering regression if `sse_headers()` no-transform is dropped (feed silently hangs; curl w/o gzip masks it).
- Import cycle: `app.mcp.helpers` / `app.telegram.normalize` must stay local imports inside `post_actions` functions (module-level import pulls `app.mcp → tools → cycle`).
- Best-effort channel ops swallow bot errors into warnings — a "deleted" post may still linger in the channel (>48h Telegram delete limit).
- Bundle path traversal guarded via `Path(name).name` in `store_bundle`; extras trusted only by basename.
- Status/period parse errors surface as 422 from the service `ValueError` — mismatched `VALID_STATUSES` between service and callers would leak bad states.

## Related docs
- modules/listener.md
- modules/rss-sources.md
- modules/archiver.md
- modules/mcp.md
- modules/frontend-admin.md
- modules/indexing.md (`GET /admin/indexing` overview; RAG worker/search)
