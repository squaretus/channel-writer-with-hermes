# Listener

## Purpose
Long-lived collection process. Boots one persistent Telethon event-listener per
account from the DB, receives incoming channel messages (read-only) and writes
them to Postgres as `status=pending`. Decoupled from the web/API process — the two
communicate only through Postgres. This is the module through which raw content
enters the system.

## Key files
- `backend/listener_main.py` — process entry: advisory-lock, reconcile loop, media download, save handlers
- `backend/app/telegram/listener.py` — `AccountListener` (Telethon boundary, one account)
- `backend/app/telegram/telegram_reader.py` <!-- removed --> — `TelegramReader` (was optional backfill/pull reader, not used in the main loop)
- `backend/app/services/reconcile.py` — `plan_reconcile` (pure diff of active vs wanted accounts)
- `backend/app/services/ingestion.py` — `should_ingest` / `ingest_fields` (pure event → row fields)

## Entry points
- `python listener_main.py` → `main()` — the process
- `AccountListener(*, account, on_message, on_album=None, wait_time=1.0).start() → me`
- `AccountListener.stop()` — disconnect
- `plan_reconcile(active_ids, db_ids) → (to_add, to_remove)`
- `TelegramReader.fetch(hours, channels, max_per_channel) → {hours, channels, items}` — backfill only <!-- removed -->

## Dependencies
- Service: `accounts` (`get_or_seed_default`, `list_accounts`, `set_status`), `messages` (`save_message`), `ingestion`, `reconcile`
- Telethon (Telethon `>=1.36,<2`, user session, read-only), optional SOCKS/HTTP proxy via `python-socks`
- DB: `accounts` (status/tg identity updates), `messages` (inserts)
- Filesystem: `settings.media_dir` (downloaded photos/thumbnails), account bundle dir (`.session`)
- External: Telegram MTProto (account bundles loaded via `app/telegram/bundle.py::load_bundle`)

## Side effects
<!-- generated, verify -->
- DB writes: inserts into `messages` (`save_message`, `status=pending`, id set explicitly — Core insert, no ORM default); updates `accounts.status` to `online`/`error` plus `last_error`, `tg_user_id`, `tg_username` on start
- Filesystem writes: media files under `media_dir/<chat_id>_<msg_id>/` (photo `0.jpg`, video/file `thumb.jpg`); media refs stored as `/api/v1/media/...` URLs on the message row
- External calls: Telethon connect + `download_media` per message/album part
- Holds one dedicated Postgres connection open for the whole process lifetime (advisory lock)
- Console `print` logging only (no structured logger)

## Invariants / assumptions
<!-- generated, verify -->
- **Read-only account**: the user account never sends or writes anything (ban risk). Posting is bot-only (other module).
- **Single instance**: `pg_try_advisory_lock(20260702)` guarantees one listener even outside Docker; second process exits immediately.
- **Album de-dup**: a message with `grouped_id` is skipped by `_handle` and handled once by `_handle_album` (one row per media group, caption = first non-empty message).
- **Ingest gate**: only channels, and only when text is non-empty OR media present (`should_ingest`).
- **De-dup at insert**: `content_hash(title, url)` + UNIQUE on `messages.hash` + `INSERT ... ON CONFLICT DO NOTHING`; `save_message` returns falsy id on conflict.
- **Proxy is explicit**: proxy used only when `account.use_proxy`; no silent fallback. Currently `USE_PROXY=false`.
- **parse_mode = html**: `message.text` yields formatted HTML so markup is preserved into the `html` column.
- Reconcile loop treats `active | failed` as "known" so failed accounts are not retried every cycle; `failed` is cleared only when the account is removed from the DB.

## Failure hotspots
<!-- generated, verify -->
- **Bad bundle / unauthorized session**: `AccountListener` constructor opens the session file and `start()` checks `is_user_authorized` — both wrapped so one bad account marks itself `error` and does not crash the pool (`_start_one`).
- **Media download failures**: caught per-message in `_download_media` (logged, empty media returned) — message still saved.
- **Telethon proxy staleness**: dead proxy with `use_proxy=true` fails the connect; no fallback by design.
- **Telethon v1↔v2 incompatibility**: pinned `<2`; API changes break the boundary.
- **Advisory-lock connection leak**: the lock connection must stay open for the whole process; if it drops, single-instance guarantee is lost.
- **`telegram_reader.py` backfill path** <!-- removed --> was separate and not exercised by the main loop — the module has since been deleted.

## Related docs
- modules/rss-sources.md (feeds into the same `messages` table)
- modules/backend-api.md (serves the collected messages + SSE)
