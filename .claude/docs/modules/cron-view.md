# Cron View

## Purpose
Read-only window into Hermes' own scheduler for the admin "Расписание" screen. It reads Hermes'
`jobs.json` (cron config on the shared volume) and the cron run history from Hermes' `state.db`, so
the owner can inspect what the agent has scheduled and how past runs went. It performs no mutations —
create/update/pause/delete are owned by the native `cronjob` toolset Hermes drives from chat.

## Key files
- `backend/app/services/hermes_cron.py`
- `backend/app/api/v1/admin_cron.py`
- `backend/app/schemas/cron.py`

## Entry points
- `GET /admin/cron/jobs?instance=` → `CronJobsOut` (all scheduled jobs + `unavailable` flag; `instance` defaults `editorial`)
- `GET /admin/cron/jobs/{name}/runs?instance=&limit=` → `CronJobRunsOut` (404 if job name unknown)
- `hermes_cron.list_jobs(cron_dir) → {jobs, unavailable}`
- `hermes_cron.job_runs(state_db, name, limit=20) → [{session_id, title, started_at}]`
- `hermes_cron.job_exists(cron_dir, name) → bool`
- `hermes_cron._friendly_ru(schedule) → str` (pure RU humanizer for interval|cron|once)

## Dependencies
- File: `<HERMES_*_CRON_DIR>/jobs.json` on the shared state volume; `instance` query param selects the
  Hermes instance (`editorial` by default, `personal` also available).
- SQLite: `<instance>` state.db (`sessions` table) — reused read-only connect from
  `services.hermes_chat._connect` (`file:…?mode=ro` + `query_only`)
- Config: `settings.hermes_paths(instance).cron_dir/state_db` (editorial falls back to `HERMES_STATE_DB`/`HERMES_CRON_DIR`)
- No Postgres, no queue. Runs sync work off the event loop via `asyncio.to_thread`.

## Side effects
<!-- generated, verify -->
- None. Pure reads of `jobs.json` (open/`json.load`) and `state.db` (read-only SELECT). No writes, no
  external calls, no cache, no async jobs.

## Invariants / assumptions
<!-- generated, verify -->
- `jobs.json` is pinned Hermes v2026.6.5 internal schema; this module only consumes it, never writes it.
- Mutations are exclusively the native Hermes `cronjob` toolset's job — this screen is view-only.
- Any read failure degrades to `unavailable: True` (frontend stub), never a 500: missing file, bad
  JSON, or an `OSError` all fall through to `{"jobs": [], "unavailable": True}`.
- Gateway rewrites `jobs.json` atomically (temp + rename); a read landing mid-swap gets exactly one
  retry before giving up as `unavailable`.
- Run history is derived, not stored: cron sessions are matched by `source='cron' AND title LIKE
  '<name> %'` (Hermes writes titles as `<name> · <date>`), so `session_id` links straight to
  `/chat/{session_id}` in the «Чаты с агентами» screen.
- Timestamps are normalized to aware UTC by `_ts`, which accepts both ISO strings (with `Z`) and unix
  floats; unparseable values become `None`.
- `_friendly_ru` handles `interval` (minutes → "раз в сутки" / "каждые N ч" / "каждые N мин"), `cron`
  (`cron: <expr>`), and `once` (`однократно DD.MM HH:MM UTC`); everything else falls back to the raw
  `display` string or `—`.

## Failure hotspots
<!-- generated, verify -->
- Race with gateway's atomic rewrite of `jobs.json` — mitigated by the single retry; a persistently
  corrupt file surfaces as `unavailable` (silent), so a schema drift in Hermes hides the schedule
  rather than erroring loudly.
- `job_runs` swallows all `sqlite3.Error`/`OSError` and returns `[]` — an empty history can mean "no
  runs" or "state.db unreadable"; the two are indistinguishable to the caller.
- `job_exists` re-reads and re-parses the whole `jobs.json` on every `/runs` call (separate from the
  `job_runs` state.db read) — two independent I/O paths per request.
- Run matching relies on Hermes' title convention `<name> %`; if Hermes changes the cron session title
  format, history silently returns nothing.

## Related docs
- modules/admin-chat.md (`_connect`, `sessions` source; run links target `/chat/{session_id}`)
- modules/hermes.md (owns cron config `jobs.json`, native `cronjob` toolset that mutates it)
- modules/persona.md (sibling view over the editorial state volume)
