# admin-chat

## Purpose
Read-only viewer of the owner's conversation with the Hermes bot plus cron-run
transcripts (for debugging "when the bot does something dumb"). Reads Hermes'
SQLite `state.db` directly off the shared volume — no copy into Postgres, no sync.
Powers the "Админ-чат" admin screen.

## Key files
- `backend/app/services/hermes_chat.py`
- `backend/app/api/v1/admin_chat.py`
- `backend/app/schemas/chat.py`

## Entry points
- `GET /admin/chat/sessions` → `ChatSessionsOut` (sessions newest-first, `unavailable` flag)
- `GET /admin/chat/sessions/{sid}/messages?before_id=&limit=` → `ChatMessagesOut` (404 on unknown `sid`)
- `list_sessions(path, limit=100) → {sessions, unavailable}`
- `get_messages(path, session_id, before_id=None, limit=300) → {messages, has_more, unavailable} | None`
  (`None` signals unknown session → route raises 404)

## Dependencies
- DB: Hermes SQLite `state.db` (tables `sessions`, `messages`), NOT our Postgres
- Config: `settings.hermes_state_db` (`HERMES_STATE_DB`, path to state.db on shared volume)
- Volume: `tgchan_hermes_state` (symlinked from `~/.hermes/state.db` by `hermes/entrypoint.sh`)

## Side effects
<!-- generated, verify -->
- None (read-only). Opens SQLite via `file:{path}?mode=ro` + `PRAGMA query_only=ON`.
- Writer (hermes) is never blocked; short 2s connect timeout (interactive admin).
- Synchronous stdlib `sqlite3` calls dispatched to a worker thread via `asyncio.to_thread`.

## Invariants / assumptions
<!-- generated, verify -->
- state.db schema is internal to Hermes 0.18; any read failure (missing file,
  schema drift after upgrade) degrades to `unavailable: true`, never a 500.
- Empty `hermes_state_db` path → immediate `unavailable` without a DB touch.
- Only roles `user | assistant | tool` are surfaced; `session_meta` is filtered out.
- `get_messages` fetches `limit+1` newest rows to derive `has_more` without a COUNT,
  then reverses to chronological order; `before_id` is the "load earlier" cursor (`id < before_id`).
- `reasoning` prefers `reasoning_content`, falls back to `reasoning`.
- Volume mounted rw (SQLite-WAL reader needs write on `-shm`), but connection is `mode=ro`.

## Failure hotspots
<!-- generated, verify -->
- Hermes upgrade changing the state.db schema → columns in SELECTs go missing →
  `sqlite3.Error` → `unavailable`. Re-verify column list against the running Hermes version.
- `tool_calls` JSON parsing: malformed/unexpected shape yields `[]` silently (`_parse_tool_calls`).
- "Edit time" is not exposed — Hermes does not store it.
- Reading before entrypoint creates the `~/.hermes/state.db` symlink → path absent → `unavailable`.

## Related docs
- modules/hermes.md
- modules/cron-view.md
