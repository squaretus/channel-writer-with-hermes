# Persona (SOUL.md)

## Purpose
Self-editable agent persona. The active persona is a file (`SOUL.md`) on the shared volume that
Hermes loads into Layer 1 of its system prompt. Both the owner (from the web "Персона" screen) and the
agent (via MCP tool `edit_soul`) can rewrite it. Every write snapshots a version into Postgres so the
owner can inspect history and revert. Edits take effect from the *next* agent session (prompt is frozen
per session).

## Key files
- `backend/app/services/soul.py` — read/write/validate + versions + revert
- `backend/app/api/v1/admin_soul.py` — web admin routes
- `backend/app/mcp/tools/read_soul.py`, `backend/app/mcp/tools/edit_soul.py` — agent-facing MCP tools (category «Персона»)
- `backend/app/models/soul_version.py` — `soul_versions` table (migration 0019)
- `backend/app/schemas/soul.py` — pydantic I/O schemas

## Entry points
- `read_soul(path) → {content, char_count, cap, unavailable}`
- `write_soul(session, path, content, author, note=None) → SoulVersion`
- `list_versions(session, limit=50) → [SoulVersion]` (newest first, UUIDv7-ordered)
- `get_version(session, version_id) → SoulVersion | None`
- `revert(session, path, version_id, author="owner") → SoulVersion | None`
- HTTP: `GET/PUT /admin/soul`, `GET /admin/soul/versions`, `GET /admin/soul/versions/{id}`, `POST /admin/soul/versions/{id}/revert`
- MCP: `read_soul()`, `edit_soul(content) → {ok, char_count, note} | {ok: false, error}`

## Dependencies
- DB: `soul_versions` (Postgres, via `AsyncSession` / `SessionLocal`)
- Filesystem: `settings.hermes_soul_path` (`HERMES_SOUL_PATH=/hermes-state/SOUL.md`) on shared volume `tgchan_hermes_state`
- Consumer (out of band): Hermes reads the file when assembling its system prompt (via symlink `~/.hermes/SOUL.md`)

## Side effects
<!-- generated, verify -->
- DB writes to: `soul_versions` (one row per write, incl. reverts)
- File writes to: `HERMES_SOUL_PATH` — atomic (temp file in same dir + `os.replace`); `os.makedirs` on the parent dir
- No async jobs, no external API calls, no cache
- Write order: file first (source of truth for "current"), then DB version snapshot

## Invariants / assumptions
<!-- generated, verify -->
- The FILE is the source of truth for the current persona; `soul_versions` is history only
- Content is validated on every write: non-empty (stripped), `≤ MAX_SOUL_CHARS` (20000), and a best-effort
  prompt-injection guard (`_INJECTION_MARKERS`) — any violation raises `SoulError` → HTTP 422 / `{ok: false}`
- Reverting writes the old content as a NEW version (linear history, never rewinds/deletes)
- Empty path or missing file → soft `unavailable` (never a 500), mirroring hermes_chat / hermes_cron
- Temp file and target must be on the same filesystem for `os.replace` atomicity
- `author` ∈ {`owner`, `agent`}; owner edits via web, agent edits via `edit_soul`
- Edits are frozen for the running session — apply from the next session (cron run = fresh session picks
  up immediately; live chat = after `session_reset`/restart)

## Failure hotspots
<!-- generated, verify -->
- `HERMES_SOUL_PATH` unset/misconfigured → writes raise `SoulError`, reads return `unavailable`
- Volume not mounted rw for MCP container → atomic write fails (mcp mounts `tgchan_hermes_state` rw)
- 20000-char cap is Hermes' prompt limit; longer content is rejected here to avoid silent truncation downstream
- Injection guard is best-effort substring match — not a full sanitizer

## Related docs
- modules/hermes.md
- modules/mcp.md
