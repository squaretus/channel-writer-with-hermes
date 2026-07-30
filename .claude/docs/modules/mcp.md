# MCP Server (tgchan tools)

## Purpose
FastMCP HTTP server exposing our Postgres-backed operations to the Hermes Agent as MCP tools:
feed collection, news status management, web research, autonomous post publishing, post edit/delete,
and persona (SOUL) editing. The channel is autonomous — there is no draft/approval tool surface anymore.
Single tool registry is the source of truth for both the running server and the admin
"MCP tools" showcase page — the UI can never drift from what Hermes actually sees.

## Key files
- `backend/app/mcp/asgi.py` — ASGI-вход под явным uvicorn + `/healthz` (штатный `custom_route`)
- `backend/mcp_main.py` — обёртка для локального запуска; в compose не используется
- `backend/app/mcp/grants_runtime.py` — кэш владельческих грантов + фильтр `tools/list`
- `backend/app/mcp/mail_helpers.py` — обёртка тела письма «данные, не инструкции»
- `backend/app/mcp/__init__.py`, `profiles.py` — загружают только explicit server-side allowlist
- `backend/app/mcp/registry.py` — FastMCP instance + `@tool(category=...)` decorator (usage tracking)
- `backend/app/mcp/tools/__init__.py` — импортирует только имена, переданные выбранным profile
- `backend/app/mcp/tools/<name>.py` — one file per tool
- `backend/app/mcp/helpers.py` — shared helpers (media paths, source-id parsing, layout)
- `backend/app/api/v1/admin_mcp.py` — `GET /admin/mcp-tools` showcase (live registry + `last_used_at` + source)
- `backend/app/models/mcp_tool_usage.py` — `mcp_tool_usage` table (migration 0010; `last_used_at` per tool name)

## Entry points
Transport: streamable-http on container port `9000`; endpoint `http://mcp-<profile>:9000/mcp`.
Запуск: `uvicorn app.mcp.asgi:app --host 0.0.0.0 --port 9000`; healthcheck — `GET /healthz`
(без Bearer), `hermes-*` зависят через `condition: service_healthy`.

Профиль `personal-mail` (контейнер `mcp-personal-mail`): `mail_search`, `mail_read`,
`mail_thread`, `mail_streams`, `mail_queue_add`, `finish_mail_pass`. `read_url` и `web_search`
в нём отсутствуют СОЗНАТЕЛЬНО — см. modules/mail-intelligence.md.

Каждый вызов тула проходит через проверку гранта в `registry.tool` (см. modules/agent-console.md):
выключенный владельцем тул возвращает `{ok:false, error:"инструмент выключен владельцем"}`.

Tools by category (`@tool(category=...)`):
- Управление редактором (только personal, category `Управление редактором`):
  `list_editorial_capabilities()` показывает общий repo-managed specialist catalog. Точное
  owner-requested изменение personal выполняет через тот же guarded editorial tool напрямую.
  Наблюдение/kill-switch: `get_editorial_status()`, `list_editorial_runs(limit=20)`,
  `set_editorial_enabled(enabled, reason="")` (стоп блокирует публикации на сервере).
  Делегированные API-runs (`request_editorial_run`/`get_editorial_run`, profile `editorial-delegated`,
  таблица `editorial_agent_requests`) выпилены — за всё время ни одного вызова.
- Сбор/лента: `editorial_feed(limit=24, offset=0)` → `{run_id, now, news, feed_shape, recent_posts}` —
  entry point of an autonomous pass: opens an `editorial_run` and returns a source-diversified window
  (no topical scoring — see modules/editorial-rails.md). Exposed ONLY on the cron surface. Checks
  kill-switch + posting-config FIRST and returns `{ok:false, next_action:"stop"}` before spending research.
  `get_pending(limit=5, offset=0, query=None)` → `{news, showing, total_pending, has_more}` — raw feed
  for the admin/manual path,
  `read_message(message_id)`, `get_posted(limit=10, query=None)`, `recent_posts(hours=24, limit=20)`,
  `find_posts(query, limit=10, include_drafts=True)`, `get_archive(limit=8)`,
  `set_status(message_ids=[...], status)`, `delete_messages(message_ids=[...])` (оба showcase-only,
  см. Публикация), `web_search(query, limit=5, time_range="year")`, `read_url(url)`.
  `get_pending`/`get_posted` `query` set → hybrid search over news (ilike ∪ RAG title vectors, best first)
  via `news_search.search_messages_live`; `get_pending` then ignores offset and returns `has_more=false`.
  `find_posts` is HYBRID over POSTS (ilike ∪ RAG title vectors, drafts+published, `include_drafts=false`
  → published only) via `news_search.search_posts_live` — dedup before drafting. See modules/indexing.md
- Публикация: `publish_researched_post(text, source_message_ids, research_refs, summary, topics,
  run_id, rationale="", media_path?, image_ref?)` — АВТОНОМНАЯ cron-публикация ровно одного
  поста (владельцу отчёт не шлётся; `evidence`-аргумент убран, единственный контент-блок —
  `duplicate_event`; `research_refs` — 1..N реально прочитанных URL, без потолка);
  `generate_editorial_image(run_id, prompt, aspect_ratio="16:9")`
  → `image_ref` (≤1 на slot, только в publish того же run_id);
  `finish_editorial_run(run_id, outcome, rationale)` — закрыть часовой slot без поста;
  `delete_post(post)`, `edit_post(post, text?, media_path?)`, `get_post_info(post)`, `latest_owner_image()`.
  `set_status(...)`, `delete_messages(...)` ещё существуют как `@tool`, но остались ТОЛЬКО в
  showcase-union `admin-read` — ни в один runnable profile не входят (cron постит через
  `publish_researched_post`). Draft/approval-тулы удалены целиком: `save_draft`, `get_draft`,
  `get_latest_draft`, `edit_draft`, `delete_draft`, `approve_draft`, `reject_draft` и мёртвый
  `publish` (был только в showcase) больше не существуют — канал автономный.
- Персона: `read_soul()`, `edit_soul(content)`

HTTP: `GET /admin/mcp-tools` — list from live `mcp._tool_manager.list_tools()` + usage + tool source.

## Dependencies
- DB: `messages`, `posts`, `post_sources` (migration 0012), `mcp_tool_usage` (0010);
  `posts.summary`/`posts.topics` (0018), `posts.external_id`/`photo_external_id` (0009)
  (`workspace_approvals` dropped in 0036, `editorial_agent_requests` — in 0038)
- Services: `app/services/messages.py`, `app/services/posts.py`, `app/services/post_actions.py`,
  `app/services/soul.py`, `app/services/news_search.py`
  (`search_messages_live` for `get_pending`/`get_posted` `query=`; `search_posts_live` for `find_posts`)
- Telegram boundary: `app/telegram/bot.py` (`send_post`, `send_message`, `md_to_html`),
  `app/telegram/normalize.py` (`strip_for_channel`, `is_ad`, `is_telegram_url`, `parse_channel_message_id`)
- External: SearXNG (`SEARXNG_URL`) for `web_search`; CloakBrowser CDP (`CLOAK_CDP_URL`) for `read_url`
  (fallback: httpx); Telegram Bot API (`api.telegram.org`, DNS-pinned; blocked by default DNS in RU)
- Config: `TELEGRAM_BOT_TOKEN`, `TG_TARGET_CHANNEL` (public channel), `TELEGRAM_HOME_CHANNEL` (owner DM),
  `media_dir`, `OWNER_IMAGES_DIR`, `HERMES_SOUL_PATH`
- Compose запускает physical profiles `personal`, `editorial-interactive`, `editorial-cron`
  с отдельными bearer tokens/networks; mounts минимальны для каждого процесса.

## Side effects
<!-- generated, verify -->
- DB writes: `mcp_tool_usage` upsert on EVERY tool call (`_record_usage`, errors swallowed);
  `posts` insert (`publish_researched_post`), status flips on `messages` (`posted`/`rejected`/`archived`),
  `post_sources` rows, SOUL version snapshots (via `services/soul.py`)
- External calls: Telegram Bot API (publish/edit/delete post), SearXNG, CloakBrowser
- Filesystem reads: media images (`_media_path`), owner images (`_newest_image`); SOUL.md read/write on shared volume

## Invariants / assumptions
<!-- generated, verify -->
- Profile allowlist is the source of truth для runtime; admin showcase загружает union только для
  чтения и показывает `profiles` каждого инструмента.
- Usage tracking must never crash a tool (`_record_usage` wraps all errors in bare `except`)
- Source-id parsing tolerates garbage: invalid UUIDs silently dropped (`_parse_source_ids`);
  non-existent message ids filtered BEFORE DB write (`_existing_message_ids`) so a FK error can't roll
  back a post whose Telegram send already succeeded
- Channel URLs are constructed only by `_channel_post_url` — the model must never fabricate post URLs
- `publish_researched_post` returns ok+warning even if the DB write fails after a successful channel send
  (the channel post is a fact)
- Idempotency of publish is now dedup-over-`posted` (migration 0037 dropped the UNIQUE on
  `posts.editorial_run_id`/`posts.autopublish_key`); a closed run no longer blocks
- Tool docstrings are the per-request prompt for Hermes — keep them short (context budget)
- Category order on the page: `Сбор/лента`, `Публикация`, `Прочее`;
  `Персона` and `Управление редактором` are not in `_CATEGORY_ORDER` → sort to the end

## Failure hotspots
<!-- generated, verify -->
- FastMCP internals: `admin_mcp.py` reads private `mcp._tool_manager.list_tools()` — a package upgrade
  can break it (fallback noted in code: switch to `await mcp.list_tools()` + `_meta`)
- Stale tool schemas after MCP rebuild: recreate matching `hermes-personal`/`hermes-editorial`, иначе gateway caches
  old `tools/list` and returns "output schema but did not return structured content" per call
- Lost image: agent forgetting `media_path` — mitigated by `_resolve_media_path` from source news
- Orphan post in channel: send succeeds but DB insert fails — handled by pre-filtering ids + ok+warning path
- `read_url` on t.me links (not opened); ad noise filtered via `normalize.is_ad` in `get_pending`

## Related docs
- modules/research.md, modules/persona.md, modules/editorial-rails.md (tool flows)
- modules/llm-proxy.md, modules/hermes.md (consumers/config of this server)
