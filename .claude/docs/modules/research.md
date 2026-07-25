# Research

## Purpose
Gives the Hermes agent its own MCP research tools so posts are written from real
external materials, not just Telegram/RSS feed text. `web_search` finds relevant
links via a self-hosted SearXNG; `read_url` fetches and extracts the article
behind a link (through a stealth browser, with an httpx fallback). Together they
replace Hermes' native web toolset, which is deliberately disabled (see Invariants).

## Key files
- `backend/app/mcp/tools/web_search.py`
- `backend/app/mcp/tools/read_url.py`
- `backend/app/services/web_media.py` (`extract_image_url`, `download_article_image`) — article image handling for `read_url`
- `backend/app/services/editorial_evidence.py` (`snapshot_text`) — bounded content snapshot/hash for receipts
- `backend/app/models/research_read.py` (`ResearchRead`) — `research_reads` receipt row
- `backend/app/telegram/normalize.py` (`is_ad`, `is_telegram_url`)
- `backend/app/services/net_guard.py` (`assert_public_url_async`, `UnsafeUrlError`) — SSRF guard on `read_url`
- `backend/app/config.py` (`searxng_url`, `cloak_cdp_url`, `media_dir`)

## Entry points
- `web_search(query, limit=5, time_range="year") → {ok, results:[{title, url, snippet, date}]}` — MCP tool, category "Сбор/лента".
- `read_url(url, include_image=False) → {ok, title, date, text, text_truncated, domain, image_url, canonical_url, research_ref, media_path?}` — MCP tool, category "Сбор/лента". `include_image=True` downloads the article image to `media_path`.
- `_extract_article(html, url) → dict` — pure trafilatura extraction (no network), shared by both fetch paths.
- `_fetch_cloak(url) → html | None` — CloakBrowser render over CDP, wrapped in an overall timeout.
- `_cloak_render(base, url) → html | None` — the actual browser trip; owns page/context/connection teardown.
- `_shutdown(closer)` — shielded, time-boxed close of one browser resource.
- `_fetch_httpx(url) → html | None` — plain GET fallback.

## Dependencies
- Service: `searxng` (compose service, metasearch) via `SEARXNG_URL`.
- Service: `cloak` / cloakserve (CloakBrowser CDP endpoint) via `CLOAK_CDP_URL`.
- External API: arbitrary target websites (article pages); `read_url` runs them through the SSRF guard (`net_guard.assert_public_url_async`) first — private/loopback targets are rejected with `{ok: False}`.
- Libraries: `httpx`, `playwright.async_api` (connect_over_cdp), `trafilatura`.
- PostgreSQL stores bounded `research_reads` receipts; no queue. Ad-filtering
  (`normalize.is_ad`) is applied by `get_pending`, not here.

## Side effects
<!-- generated, verify -->
- `read_url` persists the canonical URL, title, bounded content snapshot/hash and optional media as
  a short-lived research receipt. It does not mutate the input news item or publish anything.
- Outbound network: GET to SearXNG `/search`; CDP connection to CloakBrowser + page navigation; direct GET to target URL on httpx fallback.
- MCP usage tracking: each call updates `last_used_at` in `mcp_tool_usage` via the `@tool` wrapper (registry-level, not tool code).

## Invariants / assumptions
<!-- generated, verify -->
- Hermes' native `web` toolset is OFF (`disabled_toolsets` contains `web`): its gating dropped the working `web_search` but kept a broken `web_extract`. Research is done exclusively through these two custom tools.
- Telegram listener and RSS are equal input transports. `read_url` refuses Telegram links (`is_telegram_url`): full feed-item text comes from `read_message(message_id)`, then both source types follow the same `web_search` → multiple `read_url` research flow. Public links must point to actually read external materials.
- Extraction is a single pure function over HTML regardless of fetch path (cloak render or httpx GET) — extractor logic stays network-free and testable.
- `read_url` text is capped at 6000 chars (`text_truncated` flag) to protect the model context window; `web_search` snippet capped at 300 chars, max 15 results.
- Browser lifetime is owned at two levels, because the Chromium in `cloak` is **shared and outlives
  any single call**. Per call: `_cloak_render` creates its own `BrowserContext` (never
  `browser.new_page()`, whose context we would not hold a handle to) and closes page → context →
  connection → playwright in `finally`, each close shielded from cancellation and time-boxed, under
  one overall `_CLOAK_TOTAL_TIMEOUT`. `page.goto(timeout=…)` alone is not enough: it does not cover
  `connect_over_cdp` / `new_context` / `content()`, and a hang there pins a live tab and renderer.
  Between calls: `CLOAKSERVE_IDLE_TIMEOUT` (compose → `.env` `CLOAK_IDLE_TIMEOUT`, default 120s) makes
  cloakserve terminate Chromium after idle. Its image default is `0` = never, which left the gpu
  process spinning ~7.6% CPU around the clock on an idle box.
- Freshness signal is `date` (article publish date from trafilatura metadata / SearXNG `publishedDate`): the agent must not present an article older than ~3 months as fresh news.
- Neither tool raises on failure — every error path returns `{ok: False, error: ...}` so the agent can react instead of crashing the run.

## Failure hotspots
<!-- generated, verify -->
- CloakBrowser unavailable/timeout → `_fetch_cloak` returns None → silent fall to httpx, which fails on JS-heavy or bot-protected pages (Cloudflare/paywalls) → `{ok: False}`. Quality of `read_url` depends on `cloak` being up.
- SearXNG down or `SEARXNG_URL` unset → `web_search` returns `{ok: False}`; the whole research step yields nothing to read.
- trafilatura extracts empty text (SPA / non-article page) → `{ok: False, error: "не удалось извлечь читаемый текст"}` even though the fetch succeeded.
- Model quality: weak/free LLMs fabricate facts even when given real article text — the biggest downstream risk of this module.
- An empty `CLOAKSERVE_IDLE_TIMEOUT` crashes cloakserve at startup (`float("")`), hence the `:-120`
  guard in compose — a server `.env` predating the key must not take the browser down with it.
- Diagnosing "too many browsers": htop shows *threads* by default. One Chromium is ~10 processes
  (zygotes, gpu, network, storage, audio, renderer, crashpad) and its gpu process alone has ~26
  threads. Count processes with `ps aux | grep -c "[c]loakbrowser/chromium"` before concluding a leak.

## Related docs
- modules/mcp.md
- modules/editorial-rails.md
