# Hermes

## Purpose
The agent "brain" (Срез 2). A self-hosted Hermes Agent runs in its own container,
plays the role of the channel editor, and drives the editorial pipeline: read the
collected feed via our MCP tools, research, draft, wait for owner approval, publish.
It never talks to the model directly — it always goes through our LLM proxy — and it
never uses n8n. Container image is built from Hermes' own `install.sh`; almost all
project behaviour lives in `entrypoint.sh` (config wiring) and the baked prompts/skills.

## Key files
- `hermes/Dockerfile` — image: `python:3.11-slim` + `curl … install.sh --skip-setup --skip-browser`; adds `ddgs`; bakes SOUL/prompts/skills
- `hermes/entrypoint.sh` — all runtime wiring (volume symlinks, `config.yaml` writes, MCP inject, cron seeding); ends with `exec hermes gateway run`
- `hermes/SOUL.md` — persona/role template (`__TARGET_CHANNEL__` substituted at first-run render)
- `hermes/pipeline-prompt.txt` — main cron job prompt (fresh news → one `save_draft` → stop)
- `hermes/retro-prompt.txt` — retro cron job prompt (archive topic + fresh angle gate → `save_draft` or "nothing")
- `hermes/skills/{news-post-writer,retro-post-writer,editorial-polisher}/SKILL.md` — editorial workflows (synced into `~/.hermes/skills`) <!-- tech-article-writer removed -->
- `hermes/sync-model.sh` <!-- removed --> — legacy per-provider model sync; deleted from repo/image (proxy owns routing)

## Entry points
- `hermes gateway run` — the foreground process (also ticks cron ~every 60s)
- Cron jobs seeded first-run: `tgchan-pipeline` (`every 3h`, `pipeline-prompt.txt`), `tgchan-retro` (`every 24h`, `retro-prompt.txt`), both `--deliver telegram`
- Manual run: `hermes cron run tgchan-pipeline`
- Live chat: native Telegram bot (owner DM), `TELEGRAM_ALLOWED_USERS` allowlist

## Dependencies
- Service: LLM proxy — `${BACKEND_URL}/llmproxy/v1` (model.provider=`custom`, model.default=`custom/router`); real provider chosen there, not here
- Service: our MCP server — `mcp_servers.tgchan` at `${MCP_URL}` (default `http://mcp:9000/mcp`)
- Service: SearXNG (`web.search_backend=searxng`) — but native `web` toolset is disabled, so research goes through our MCP `web_search`/`read_url` instead
- External: Telegram Bot API (`api.telegram.org`, DNS-pinned in compose; `TELEGRAM_FALLBACK_IPS` for RU DNS/DoH block)
- Shared volume `tgchan_hermes_state` (`/hermes-state`): `state.db`, `cron/jobs.json`, `SOUL.md` — symlinked from `~/.hermes/…`
- Env: `TG_TARGET_CHANNEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_HOME_CHANNEL`, `TELEGRAM_ALLOWED_USERS`, `TOOL_SEARCH_MODE`, `MODEL_CONTEXT_LENGTH`, `CLARIFY_TIMEOUT`, `TG_PIPELINE_SCHEDULE`, `TG_RETRO_SCHEDULE`, `STT_ENABLED`, `STT_OPENAI_MODEL`
- STT (voice-message transcription): `stt.provider=openai` pointed at the LLM proxy — `STT_OPENAI_BASE_URL=$PROXY_URL` → `/llmproxy/v1/audio/transcriptions`; real speech model/key chosen there

## Side effects
<!-- generated, verify -->
- Writes `~/.hermes/config.yaml` on every boot via `hermes config set …` + a Python YAML patch (idempotent overwrite of `mcp_servers`, `tools.tool_search`, `fallback_providers`, `agent.disabled_toolsets`)
- Creates/repairs symlinks `~/.hermes/{state.db,cron,SOUL.md}` → `/hermes-state/…`; migrates any pre-existing non-symlink files onto the volume once
- Renders `SOUL.md` onto the volume **on every boot** (`sed __TARGET_CHANNEL__`), backing the previous active file up to `SOUL.md.bak`: the repository is the source of truth (16.07.2026). It used to render only-if-absent, so repo edits never reached the container — see modules/persona.md
- Copies project skills over `~/.hermes/skills/<name>` on every boot (overwrites project-owned skill dirs, leaves bundled/user skills)
- Syncs `tgchan-pipeline`/`tgchan-retro` cron jobs on every boot (`sync_cron_job` → `hermes cron edit`/`create`, always `--deliver local`); no `.seeded` marker
- Runtime: writes chat history/sessions to `state.db`; writes `cron/jobs.json` when the owner manages schedule from chat (native `cronjob` toolset)
- Sends editorial previews/reports to the owner DM (`TELEGRAM_HOME_CHANNEL`); publishes to the public channel only via MCP `publish`/`approve_draft` (manual path) or `publish_researched_post` (autonomous cron — needs a `run_id` from `editorial_feed`, see modules/editorial-rails.md)
- Cron MCP surface is a separate server `tgchan-autopublisher` with an explicit `tools.include` allowlist (`AUTOPUBLISH_TOOLS` in entrypoint): `editorial_feed`, `get_pending`, `get_archive`, `recent_posts`, `read_message`, `web_search`, `read_url`, `publish_researched_post` — no `save_draft`/`approve_draft`
- STT wiring (when `STT_ENABLED` != false, default true): `hermes config set stt.enabled/provider=openai/openai.model=$STT_OPENAI_MODEL` + `export STT_OPENAI_BASE_URL=$PROXY_URL` and `VOICE_TOOLS_OPENAI_KEY=proxy` (placeholder — proxy ignores it). Native Hermes 0.18 STT transcribes voice notes through our proxy → our admin-managed speech provider; bot replies in text (TTS out of scope). No speech provider connected → proxy returns 503

## Invariants / assumptions
<!-- generated, verify -->
- **Static Hermes config**: model is always `custom/router` → proxy; `fallback_providers=[]`. No per-provider sync (`sync-model.sh` retired). Routing/failover/reasoning-shaping all live in the proxy.
- **home channel = owner DM**, not the public channel. Cron reports and previews go to the DM; posting to the public channel is owner-approved only.
- **First-run-only authority on the volume**: after `.seeded` and after the initial `SOUL.md` render, the volume files are authoritative — owner/agent edits survive restarts and are never clobbered by re-seeding.
- **Toolset gating**: only pipeline tools are exposed — MCP `tgchan` + clarify + `cronjob`. A long `disabled_toolsets` list (terminal, code, browser, file, web, memory, vision…) keeps the weak local model on-pipeline and the context small. `disabled_toolsets` lives under `agent.` (nested), NOT top-level — cron/gateway read the nested key.
- **`web` toolset OFF on purpose**: native web toolset drops the working `web_search` but keeps the broken `web_extract`; research uses our own MCP `web_search`+`read_url`.
- **`cronjob` toolset ON on purpose**: owner edits schedule from chat; native tool writes correct `jobs.json`. Hermes hard-disables cronjob *during* cron runs, so self-scheduling only happens in live chat.
- **Tool Search** (`TOOL_SEARCH_MODE`, default `auto`, and `auto` is what `.env` uses): model sees three bridges (`tool_search`/`tool_describe`/`tool_call`) instead of full MCP schemas. `on` was tried first and reverted — with it the model called a direct `get_pending` that wasn't exposed and burned turns on `tool_search`/`tool_describe` (commit e264488).
- **prompts/resources disabled** for `tgchan` (`tools: {prompts:false, resources:false}`) — FastMCP declares those capabilities even when empty, adding 4 dead tool schemas.
- **One run = one draft**: pipeline/retro prompts + SOUL forbid re-`save_draft`, `publish`, and reprinting the post; agent stops after `save_draft` (owner already got the preview from the platform).
- `agent.max_turns=40`, `api_max_retries=2`, `clarify_timeout` default 6h (owner may be asleep), `cron.wrap_response=false` (clean DM delivery).

## Failure hotspots
<!-- generated, verify -->
- **Stale MCP tool defs after mcp rebuild**: gateway caches `tools/list`; if a tool's result shape changes, every call errors "has an output schema but did not return structured content" until `docker compose restart hermes`.
- **RU network blocks**: `api.telegram.org` blocked by DNS and DoH → requires compose DNS pin + `TELEGRAM_FALLBACK_IPS`, else the Telegram adapter hangs on discovery.
- **Symlink init ordering**: `state.db`/`cron`/`SOUL.md` symlinks must exist *before* the first `hermes` CLI call (it creates those files); wrong order leaves files off the volume.
- **`.seeded` marker loss**: deleting the cron volume/marker re-seeds pipeline/retro and would resurrect owner-deleted jobs.
- **Config drift**: entrypoint rewrites `config.yaml` every boot; manual edits to the managed keys are overwritten. `config.yaml` is intentionally NOT exposed to the agent (would break routing/tools).
- **Weak model behaviour**: without tight toolset gating + short docstrings, the local/free model wanders into terminal/code or blows the provider context limit; drafts may fabricate facts (SOUL/prompts forbid it, quality still bounded by model strength).
- **Tool name prefix in chat mode**: Hermes exposes tools as `mcp__tgchan__<name>`; SOUL tells the model to call the exact listed name (Groq validates names).

## Related docs
- modules/mcp.md — the tool surface Hermes drives (get_pending/save_draft/publish/…)
- modules/llm-proxy.md — the proxy Hermes always routes through
- modules/persona.md — SOUL.md self-editing (read_soul/edit_soul, versions)
- modules/cron-view.md — read-only schedule screen over `jobs.json`
- modules/admin-chat.md — owner ↔ Hermes chat read from `state.db`
- modules/research.md — web_search/read_url research path
