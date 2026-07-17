# MCP Server (tgchan tools)

## Purpose
FastMCP HTTP server exposing our Postgres-backed operations to the Hermes Agent as MCP tools:
feed collection, news status management, web research, post publishing, drafts/approval, and persona
(SOUL) editing. Single tool registry is the source of truth for both the running server and the admin
"MCP tools" showcase page — the UI can never drift from what Hermes actually sees.

## Key files
- `backend/mcp_main.py` — thin entry point (`mcp.run(transport="streamable-http")`)
- `backend/app/mcp/__init__.py`, `profiles.py` — загружают только explicit server-side allowlist
- `backend/app/mcp/registry.py` — FastMCP instance + `@tool(category=...)` decorator (usage tracking)
- `backend/app/mcp/tools/__init__.py` — импортирует только имена, переданные выбранным profile
- `backend/app/mcp/tools/<name>.py` — one file per tool
- `backend/app/mcp/helpers.py` — shared helpers (media paths, source-id parsing, owner-notify, layout,
  `_draft_dict` — single draft response shape reused by `get_latest_draft`/`get_draft`)
- `backend/app/api/v1/admin_mcp.py` — `GET /admin/mcp-tools` showcase (live registry + `last_used_at` + source)
- `backend/app/models/mcp_tool_usage.py` — `mcp_tool_usage` table (migration 0010; `last_used_at` per tool name)

## Entry points
Transport: streamable-http on container port `9000`; endpoint `http://mcp:9000/mcp`.

Tools by category (`@tool(category=...)`):
- Управление редактором (только personal): `list_editorial_capabilities()` показывает общий
  repo-managed specialist catalog; `request_editorial_run(instruction, mode, skill)` создаёт
  audited `research|draft|task` delegation на отдельном API registry без публикации. Точное
  owner-requested изменение personal выполняет через тот же guarded editorial tool напрямую.
  `delegation_modes` из frontmatter запрещает запуск cron/direct-only skill в несовместимом API-mode.
- Workspace approvals (personal): `request_workspace_approval(operation, payload, summary?)` создаёт
  pending-запрос и возвращает `clarify.question/choices`; Hermes обязан показать их владельцу через
  `clarify` (Telegram inline-кнопки), затем вызвать `decide_workspace_approval(approval_id, approved,
  owner_response)` и только после approved=true получить one-shot token через `get_workspace_approval`.
- Сбор/лента: `editorial_feed(limit=24, offset=0)` → `{run_id, now, news, feed_shape, recent_posts}` —
  entry point of an autonomous pass: opens an `editorial_run` and returns a source-diversified window
  (no topical scoring — see modules/editorial-rails.md). Exposed ONLY on the cron surface.
  `get_pending(limit=5, offset=0, query=None)` → `{news, showing, total_pending, has_more}` — raw feed
  for the admin/manual path,
  `read_message(message_id)`, `get_posted(limit=10, query=None)`, `recent_posts(hours=24, limit=20)`,
  `find_posts(query, limit=10, include_drafts=True)`, `get_archive(limit=8)`,
  `set_status(message_ids=[...], status)`, `delete_messages(message_ids=[...])`,
  `web_search(query, limit=5, time_range="year")`, `read_url(url)`.
  `get_pending`/`get_posted` `query` set → hybrid search over news (ilike ∪ RAG title vectors, best first)
  via `news_search.search_messages_live`; `get_pending` then ignores offset and returns `has_more=false`.
  `find_posts` is HYBRID over POSTS (ilike ∪ RAG title vectors, drafts+published, `include_drafts=false`
  → published only) via `news_search.search_posts_live` — dedup before drafting. See modules/indexing.md
- Публикация: `publish(text, source_message_id?, media_path?, source_message_ids?, summary?, topics?)`,
  `delete_post(post)`, `edit_post(post, text?, media_path?)`, `get_post_info(post)`, `latest_owner_image()`
- Черновики/одобрение: `save_draft(text, ...)`, `approve_draft(draft_id?)`, `get_latest_draft()`,
  `get_draft(draft_id)` (same shape as `get_latest_draft` but by id; bad/foreign/non-draft id → `ok:false`),
  `edit_draft(text, draft_id?)`, `reject_draft(draft_id?)`, `delete_draft(draft_id?)`
- Персона: `read_soul()`, `edit_soul(content)`

HTTP: `GET /admin/mcp-tools` — list from live `mcp._tool_manager.list_tools()` + usage + tool source.

## Dependencies
- DB: `messages`, `posts`, `post_sources` (migration 0012), `mcp_tool_usage` (0010);
  `posts.summary`/`posts.topics` (0018), `posts.external_id`/`photo_external_id` (0009),
  `workspace_approvals` (0031)
- Services: `app/services/messages.py`, `app/services/posts.py`, `app/services/post_actions.py`,
  `app/services/soul.py`, `app/services/post_style_lint.py`, `app/services/news_search.py`
  (`search_messages_live` for `get_pending`/`get_posted` `query=`; `search_posts_live` for `find_posts`)
- Telegram boundary: `app/telegram/bot.py` (`send_post`, `send_message`, `md_to_html`),
  `app/telegram/normalize.py` (`strip_for_channel`, `is_ad`, `is_telegram_url`, `parse_channel_message_id`)
- External: SearXNG (`SEARXNG_URL`) for `web_search`; CloakBrowser CDP (`CLOAK_CDP_URL`) for `read_url`
  (fallback: httpx); Telegram Bot API (`api.telegram.org`, DNS-pinned; blocked by default DNS in RU)
- Config: `TELEGRAM_BOT_TOKEN`, `TG_TARGET_CHANNEL` (public channel), `TELEGRAM_HOME_CHANNEL` (owner DM),
  `media_dir`, `OWNER_IMAGES_DIR`, `HERMES_SOUL_PATH`
- Compose запускает physical profiles `personal`, `editorial-interactive`, `editorial-cron`,
  `editorial-delegated` с
  отдельными bearer tokens/networks; mounts минимальны для каждого процесса.

## Side effects
<!-- generated, verify -->
- DB writes: `mcp_tool_usage` upsert on EVERY tool call (`_record_usage`, errors swallowed);
  `posts` insert (publish/save_draft), status flips on `messages` (`posted`/`rejected`/`archived`),
  `post_sources` rows, SOUL version snapshots (via `services/soul.py`)
- External calls: Telegram Bot API (publish/edit/delete post, owner draft preview), SearXNG, CloakBrowser
- Filesystem reads: media images (`_media_path`), owner images (`_newest_image`); SOUL.md read/write on shared volume
- Owner notifications: `save_draft`/`edit_draft` send EXACTLY two messages to owner DM (header + rendered post)
- Workspace approval side effects: `request_workspace_approval` inserts/reuses pending row;
  `decide_workspace_approval` flips it to approved/denied after Hermes `clarify`; `get_workspace_approval`
  issues a short-lived one-shot token only for approved rows.

## Invariants / assumptions
<!-- generated, verify -->
- Profile allowlist is the source of truth для runtime; admin showcase загружает union только для
  чтения и показывает `profiles` каждого инструмента.
- Usage tracking must never crash a tool (`_record_usage` wraps all errors in bare `except`)
- Source-id parsing tolerates garbage: invalid UUIDs silently dropped (`_parse_source_ids`);
  non-existent message ids filtered BEFORE DB write (`_existing_message_ids`) so a FK error can't roll
  back a post whose Telegram send already succeeded
- Channel URLs are constructed only by `_channel_post_url` — the model must never fabricate post URLs
- Draft = clean channel text (`strip_for_channel` in save/edit removes CTA tail + "Источник" line)
- `publish` returns ok+warning even if the DB write fails after a successful channel send (post is a fact)
- Dedup is at the POST level: `overlapping_recent_post` (topic overlap in 24h) is a soft nudge (`warning`), not a block
- Tool docstrings are the per-request prompt for Hermes — keep them short (context budget)
- Approval decision tools are not a sandbox bypass: sandbox still verifies operation + payload hash +
  one-shot token before write/delete/exec.
- Category order on the page: `Сбор/лента`, `Публикация`, `Черновики/одобрение`, `Прочее`;
  `Персона` is not in `_CATEGORY_ORDER` → sorts to the end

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
- features/ (approval, research, persona flows — see ARCHITECTURE modules approval/research/persona)
- modules/llm-proxy.md, modules/hermes.md (consumers/config of this server)
