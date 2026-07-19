# RSS Sources

## Purpose
Pulls news from RSS/Atom web feeds (Hacker News, Ars Technica, etc.) and normalizes each
entry into the shared `messages` table so the agent sees a single feed alongside Telegram.
Feeds are managed from the admin "Источники" screen; a background poller in the backend
lifespan fetches and ingests them.

## Key files
- `backend/app/tasks/rss_poller.py` — background poll loop (I/O boundary: httpx fetch + feedparser parse)
- `backend/app/services/rss.py` — pure entry normalization (no network, unit-testable)
- `backend/app/services/feeds.py` — feed CRUD + default-feed seeding
- `backend/app/api/v1/admin_feeds.py` — admin CRUD router
- `backend/app/models/feed.py` — `Feed` model / `feeds` table
- `backend/app/schemas/feed.py` — pydantic schemas + url/title validation

## Entry points
- `run_poller()` — infinite poll loop started in backend lifespan (interval `settings.rss_poll_interval`)
- `poll_feed(client, feed) → int` — poll one feed, save new entries, return count added
- `rss.parse_entry(entry, *, feed_title, host, now) → (fields, image_url) | (None, None)`
- `rss.strip_html(s) → str`, `rss.pick_image(entry) → str|None`, `rss.feed_host(url) → str`
- `feeds_svc.list_feeds / enabled_feeds / create_feed / update_feed / delete_feed / seed_default_feeds`
- HTTP: `GET /admin/feeds?q=`, `POST /admin/feeds`, `PATCH /admin/feeds/{id}`, `DELETE /admin/feeds/{id}`

## Dependencies
- DB: `feeds` (source of truth for feeds), `messages` (ingestion target, shared with TG)
- External: httpx (feed fetch + image download), feedparser (RSS/Atom parse)
- Services: `messages_svc.save_message` (dedup insert), `telegram.normalize.content_hash` (shared dedup key),
  `net_guard.assert_public_url_async` (SSRF guard on `feed.url` and image URL before fetch)

## Side effects
<!-- generated, verify -->
- DB writes to: `messages` (INSERT new entries, status=`pending`, `source_type='rss'`, `account_id=NULL`);
  `feeds` (per-poll `last_ok_at`/`last_error` via `_mark`)
- External calls: GET each enabled feed URL; GET entry image URL
- Filesystem: entry image downloaded to `media_dir/rss_<hash8>/0.jpg`, exposed as `/api/v1/media/<dir>/0.jpg`
- Async jobs: none (runs as an in-process lifespan task, not a queue job)
- Cache usage: none

## Invariants / assumptions
<!-- generated, verify -->
- Dedup is centralized on `content_hash(title, url)` → `messages.hash` UNIQUE + `save_message` ON CONFLICT
  DO NOTHING; RSS shares the exact same hash scheme as TG.
- `parse_entry` returns `(None, None)` for entries missing title OR url — skipped silently.
- `messages.html` is left empty for RSS: raw feed HTML does not fit the UI whitelist; the dialog renders
  plain text (`strip_html` output) with pre-wrap, so paragraph breaks must survive normalization.
- Full article text preference: `content:encoded` / Atom `<content>` over `summary`/`description`
  (picks the longest stripped candidate; falls back to title).
- Only the first 30 entries per feed are processed per poll.
- `received_at` = entry `published_parsed`/`updated_parsed` (UTC), else `now`.
- url/title are validated/stripped ONLY in pydantic schemas (`_clean_url` requires http(s)); a malformed
  url in DB would loop the poller with errors — validation is the single guard.
- `feeds.url` is UNIQUE; default feeds seeded idempotently only when table is empty.

## Failure hotspots
<!-- generated, verify -->
- A feed URL that 404s / times out: `poll_feed` raises, caught per-feed in `_poll_all_once`, written to
  `feeds.last_error`; loop continues with other feeds.
- Image download failures are swallowed (`_download_image` returns `[]`) — entry saved without media.
- feedparser tolerance: broken/partial feeds may yield empty `entries` → 0 added, no error surfaced.
- `_mark` opens its own session after the poll session closed — a feed deleted mid-poll → `session.get`
  returns None, mark skipped (no crash).
- The whole `run_poller` loop is wrapped so one bad cycle doesn't kill the task; it sleeps and retries.

## Related docs
- modules/listener.md (TG counterpart, same `messages` sink)
- modules/backend-api.md (message statuses, media serving)
