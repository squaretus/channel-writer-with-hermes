# Archiver

## Purpose
Background loop that ages out stale fresh news. Once an hour it flips `pending` messages older than
`pending_max_age_days` (14) to `archived`. Keeps the fresh feed (`get_pending`) clean so the main
pipeline only posts recent items, while stale news survives for retro-posts (`get_archive`). It never
deletes rows.

## Key files
- `backend/app/tasks/archiver.py`
- `backend/app/services/messages.py` (`archive_stale`)
- `backend/app/main.py` (lifespan wiring)
- `backend/app/services/supervisor.py` (`Supervisor` — keeps the loop alive/restarts it)

## Entry points
- `run_archiver() → None` — infinite loop, wrapped in a `Supervisor` in FastAPI lifespan.
- `messages_svc.archive_stale(session, max_age_days) → int` — one archival pass, returns rows flipped.

## Dependencies
- DB: `messages` (reads/updates `status`, filters by `received_at`)
- Config: `settings.pending_max_age_days` (default 14)
- Session: `database.SessionLocal`
- Runs alongside RSS poller (`run_poller`) and provider-retry in the same lifespan, each under a `Supervisor`.

## Side effects
<!-- generated, verify -->
- DB writes to: `messages` (`status` pending → archived), one commit per non-empty pass.
- Logs archived count to stdout: `[archiver] в архив ушло N новостей ...`.
- No external calls, no queue, no cache.

## Invariants / assumptions
<!-- generated, verify -->
- Cutoff is computed per pass as `now(UTC) - max_age_days` against `received_at`.
- Only `pending` rows are affected; other statuses (posted/rejected/archived) are untouched.
- `archived` is terminal for the fresh feed but reachable via `get_archive` / `list_archive_unused`
  for the retro pipeline. Archiving is non-destructive (no delete).
- Interval is hardcoded (`_ARCHIVE_INTERVAL = 3600s`); the threshold is measured in days, so hourly
  granularity is sufficient.
- Single-instance assumption: the loop runs in the backend web process, not in the listener.

## Failure hotspots
<!-- generated, verify -->
- Loop swallows all exceptions per iteration (`except Exception` → log + continue), so a broken DB
  session won't crash the process but will silently skip archiving until it recovers.
- `received_at` must be timezone-aware (UTC) for the cutoff comparison to be correct; naive timestamps
  would mis-classify what is "stale".
- Task is cancelled on lifespan shutdown via `Supervisor.stop()`; no graceful drain of an in-flight pass.
  A crash *before* the while-loop (e.g. import/session-factory error) is caught by the `Supervisor`,
  which logs and restarts, rather than silently killing the task.

## Related docs
- modules/rss-sources.md (sibling lifespan poller, feeds the same `messages` table)
- modules/mcp.md (`get_pending` / `get_archive` consumers, retro pipeline)
