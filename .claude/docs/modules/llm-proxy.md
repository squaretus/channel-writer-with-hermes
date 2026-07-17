# llm-proxy

## Purpose
Own OpenAI-compatible proxy that Hermes always talks to (`model.base_url =
http://backend:8000/llmproxy/v1`). Forwards `chat/completions` to the first working real provider,
reshaping every request per that provider's docs, doing quota-aware failover and stream
passthrough. Doubles as the source of truth for provider quota: status/cooldown/remaining are
updated passively from real provider responses (no active polling needed for the proxy path). All
providers are managed from the admin UI (types, keys, order, reasoning, usage dashboard).

## Key files
- `backend/app/services/llm_proxy.py` — proxy core: `proxy_chat`, `proxy_transcription` (STT), failover loop, SSE streaming, usage accounting
- `backend/app/services/transcription.py` — ASR helper: `build_transcription_data`, `transcribe_audio` (multipart POST `/audio/transcriptions`, auth-only headers)
- `backend/app/services/assets/stt_sample.m4a` — built-in audio sample for the speech-provider test button
- `backend/app/api/llm_proxy_router.py` — `/llmproxy/v1/chat/completions` + `/audio/transcriptions` (STT) + `/models` stub
- `backend/app/api/v1/admin_llm.py` — provider CRUD, move, unified test, model listing, agent-config
- `backend/app/api/v1/admin_usage.py` — usage dashboard endpoints
- `backend/app/services/llm_adapt.py` — pure per-type request adaptation
- `backend/app/services/llm_providers.py` — CRUD, `ordered_candidates`, `provider_roles`, `build_agent_config`
- `backend/app/services/provider_types.py` — type registry (single source of truth), `token_param`, `PROTECTED_BODY_KEYS`
- `backend/app/services/quota.py` — `parse_probe`, `parse_chat_content`, duration parsing
- `backend/app/services/llm_usage.py` — usage extraction (incl. stream tail) + record + aggregates
- `backend/app/services/llm_models.py` — per-type model listing (chat|embedding|speech via `category`)
- `backend/app/services/model_cache.py` — `refresh_provider_models` (own SessionLocal) + `schedule_models_refresh` (fire-and-forget)
- `backend/app/services/quota_monitor.py` — background probe + live provider test
- `backend/app/services/quota.py` — passive quota parsing incl. `_retry_seconds` (retry-after-ms / OpenRouter `x-ratelimit-reset` epoch / Gemini `RetryInfo.retryDelay`)
- `backend/app/tasks/provider_retry.py` — `run_provider_retry` background loop (in lifespan via `Supervisor`) that revives cooled-down providers; timing-aware via `due_for_retry`
- `backend/app/models/llm_provider.py`, `backend/app/models/llm_usage.py`,
  `backend/app/models/llm_provider_route.py`
- migrations 0013 (llm_usage) · 0014 (error_detail) · 0015 (provider_type/extra_params) · 0016 (FK CASCADE) · 0017 (request_body/response_body) · 0020 (category + models_cache/models_fetched_at/models_error) · 0029 (agent routes)

## Entry points
- `proxy_chat(body: dict) → Response | StreamingResponse` — the whole proxy (POST /llmproxy/v1/chat/completions)
- `proxy_transcription(audio, filename, content_type) → Response` — STT proxy (POST /llmproxy/v1/audio/transcriptions): forwards audio to the first working **speech** candidate (`ordered_candidates(category="speech")`), failover, quota update + usage row (tokens null); empty speech chain → 503 (no fallback); all provider bodies (OpenAI `{text}`) passed through as-is
- `adapt_request(body, *, model, max_tokens, provider_type, reasoning_effort, extra_params) → dict` (pure)
- `ordered_candidates(providers, now, category="chat") → list[LlmProvider]` — real failover order of ONE category (also drives UI roles); chat proxy/agent-config call with default `chat`, STT proxy calls `category="speech"`
- `provider_roles(providers, now) → {id: (role, index)}` — primary/fallback/no_key/disabled for UI, computed INDEPENDENTLY per category (every tab has its own primary→fallback chain)
- `run_provider_test(client, provider, now)` / `run_embedding_test(client, provider, now)` / `run_speech_test(client, provider, now)` — live chat / embedding / speech probe behind the unified `/test`; all return `(ui_result, probe_res)`. `run_speech_test` posts the built-in `stt_sample.m4a` and returns the recognized `text` as `content` (`kind="speech"`); no token usage
- `build_agent_config(providers, now) → AgentConfig` — resolved primary+fallbacks+revision (internal hermes sync)
- `route_candidates(session, route)` — route-owned failover for `custom/general` and
  `custom/editorial`; editorial membership additionally requires eval certification.
- `run_provider_retry()` — lifespan background loop (Supervisor); every `provider_retry_tick`s revives providers cooled-down long enough
- `due_for_retry(providers, now, default_interval) → list[LlmProvider]` (pure) — which cooled-down providers are ripe to re-probe (uses provider timing / falls back to interval)
- `parse_probe(status_code, headers, body_text, now) → dict` — response → status/cooldown/remaining
- `extract_usage` / `extract_stream_usage(tail)` / `extract_stream_error(tail)` (pure)
- `record_usage(**kw)` — fire-and-forget usage row (never raises)
- `refresh_provider_models(provider_id)` — live model fetch → cache into `llm_providers.models_cache`; on fetch error keeps previous cache, records `models_error`
- admin routes: `GET/POST/PATCH/DELETE /admin/llm-providers`, `POST .../{id}/move`,
  `POST .../{id}/test` (unified: chat → model answer, embedding → vector, **speech → recognized text via built-in audio sample**; the standalone `/check` route was REMOVED),
  `POST /llmproxy/v1/audio/transcriptions` (multipart UploadFile, cap `proxy_audio_max_bytes` ~26 MB → 413; other form fields ignored — proxy dictates model/key),
  `GET /admin/llm-provider-types`, `POST /admin/llm-provider-types/{type}/models`,
  `GET /admin/llm-providers/{id}/models` (from DB cache, no network), `POST .../{id}/models/refresh` (live → cache),
  `GET /admin/agent-config`
- usage routes: `GET /admin/llm-usage?period=&source=&recent_limit=`, `GET /admin/llm-usage/{id}`

## Dependencies
- Service: real LLM providers (Gemini / OpenRouter / Groq / OpenCode Zen / Ollama local / Ollama Cloud / KiloCode / any OpenAI-compat)
- Consumer: Hermes Agent — chat via custom provider; STT (`stt.provider=openai`) points `STT_OPENAI_BASE_URL` at `/llmproxy/v1` → `/audio/transcriptions`
- DB: tables `llm_providers`, `llm_provider_routes`, `llm_usage`
- HTTP: shared `httpx.AsyncClient` in `llm_proxy` (connect 10s / read 300s — long streams)
- Ollama reached via `host.docker.internal` (backend has `extra_hosts: host-gateway` in compose)
- Config: `provider_retry_enabled` / `provider_retry_interval` (default cooldown) / `provider_retry_tick` (loop cadence) / `proxy_audio_max_bytes` (STT upload cap ~26 MB) in `config.py`

## Side effects
<!-- generated, verify -->
- DB writes to `llm_providers`: `_update_status` overwrites status/cooldown/remaining/limits/checked_at on every forward outcome
- DB writes to `llm_usage`: one row per forward attempt (incl. failover errors), plus test/probe rows
- Stream usage row is written on a **background task** (`_record_usage_bg`), not awaited in the generator `finally`
  (StreamingResponse cleanup cancels the request task → `CancelledError` would skip `record_usage`'s `except Exception`)
- Request/response bodies persisted **only on error** (network → request body; non-200 → request+response;
  in-stream error → request + 16 KB stream tail); successful calls store empty bodies (DB bloat guard), capped at 200 KB
- `_inject_routing_contract` mutates `body["messages"]` in place (adds a system contract) when Tool Search bridge `tool_call` is present
- stdout diagnostics: `[proxy] msgs=… stream=… tools=… routing_contract=…: <tool names>` per request
- POST `/test` triggers a live request to the provider (burns a tiny bit of quota) and writes quota status via `_write_status`: **chat + embedding + speech** (chat → `run_provider_test` model answer; embedding → `run_embedding_test` POST `/embeddings` returning vector dims/preview; **speech → `run_speech_test` POST `/audio/transcriptions` with the built-in `stt_sample.m4a`, returns recognized text**). PATCH model still auto-runs the internal `check_provider` quota probe on model change — **chat-only** (there is no light audio-less probe for speech → speech quota only refreshed via the test button; the internal `check_provider` stays; only the public `/check` route was removed)
- STT forward (`proxy_transcription`) writes one `llm_usage` row per attempt (`source="proxy"`, **tokens null** — ASR has no token metering) + `_update_status` quota; request/response bodies only persisted on error (same policy as chat)
- create/update schedule a fire-and-forget `refresh_provider_models` (own SessionLocal); model listing writes `models_cache/models_fetched_at/models_error` to `llm_providers`

## Invariants / assumptions
<!-- generated, verify -->
- Failover is **until first response byte** (HTTP 200 or a returned status); an already-streaming 200 is committed and not retried even if it later carries an in-stream error frame
- Type registry (`provider_types.REGISTRY`) is the single source of truth for provider types: `gemini | openrouter | groq | opencode | ollama` (local "Ollama Local", no key) `| ollama_cloud` (base `https://ollama.com/v1`, needs key) `| kilocode` (base `https://api.kilo.ai/api/gateway`, needs key) `| openai_compat` (editable base_url + extra_params). Adding a type = registry entry + `ProviderTypeId` Literal in `schemas/llm_provider.py` + optional listing branch in `llm_models.py`; the add-provider form is data-driven from `GET /admin/llm-provider-types`
- Each `ProviderType` declares which categories it fits via `categories: frozenset[str]` (exposed as `ProviderTypeOut.categories`): **chat** — all types; **embedding** — gemini/openrouter/ollama/openai_compat; **speech** — groq/openai_compat. The add-provider form filters the type list by the active tab's category
- `infer_type` (base_url → type) checks `ollama.com` **before** local `ollama` and `kilo.ai` before generic — both cloud hosts contain the substring "ollama"/generic, so order matters
- `provider_type` is immutable after create; for fixed types `base_url` is registry-owned (client value ignored / 422 on PATCH)
- `extra_params` allowed only for `openai_compat`; `PROTECTED_BODY_KEYS` (model/messages/stream/tools/tool_choice/stream_options) can never be overridden — enforced both at schema validation and at merge in `adapt_request`
- Output cap key is chosen by the type's `token_param`: opencode/groq → `max_completion_tokens` (max_tokens breaks/deprecated), others → `max_tokens`; incoming `max_tokens` is always relocated to the right key
- Reasoning: strip everything Hermes added, then set the per-type form — Gemini top-level `reasoning_effort` (none disables), OpenRouter object `reasoning:{effort}`, Groq only for reasoning models (+`reasoning_format: hidden` with tools unless gpt-oss); `off` → send nothing
- Ollama has `needs_key=false` → no `Authorization` header (`auth_headers` returns {})
- STT is **multipart, not JSON**: transcription uses `auth_headers` only (NOT `provider_headers`, which sets `Content-Type: application/json`) — httpx sets the multipart boundary from `files=`. `build_transcription_data` sends `{model=prov.model, **extra_params}`; `model`/`file` are protected keys (can't be overridden via `extra_params`). Speech-provider model/key comes from the admin registry; Hermes-side `STT_OPENAI_MODEL`/`VOICE_TOOLS_OPENAI_KEY` are placeholders the proxy ignores
- Providers have a `category` (`chat | embedding | speech`, immutable, indexed `String(20)` — **no CHECK, so `speech` needed no migration**; default/legacy `None` treated as `chat`). The three tabs are **independent** — there is no cross-category clone/import (removed): each tab adds providers directly.
- Один chat provider может одновременно иметь memberships `general` и `editorial`: ключ/model/quota
  общие, а position и editorial eval certification независимы. Это позволяет personal и specialist
  использовать одних провайдеров без копирования rows/credentials.
- `provider_roles` computes primary→fallback **independently per category**: it loops over the distinct categories present and calls `ordered_candidates(providers, now, category=cat)` for each, so every tab has its own chain/roles/reorder. **chat** is consumed by Hermes (`build_agent_config` + chat proxy call `ordered_candidates` default `category="chat"`); **embedding** is now consumed by the RAG indexer/search — `services/embeddings.get_embedding_provider` = `ordered_candidates(category="embedding")[0]`, POST `/embeddings` on that provider (see modules/indexing.md); **speech** is now consumed too — Hermes STT → `proxy_transcription` → `ordered_candidates(category="speech")`, POST `/audio/transcriptions` (see features/voice-stt.md)
- Chain order is server-owned: `ordered_candidates(providers, now, category)` = same-category + enabled + has-key + base_url + model, sorted by `position`, available (not error/cooldown) first; `provider_roles`/UI derive from the same function
- Position is assigned/resequenced **within a category**: create → tail of same-category; `POST /{id}/move` swaps + resequences among same-category providers, returns list sorted by `(category, position)`
- Enable guard: `update_provider` with `enabled=True` and empty `model` raises → 422 (can't enable a provider with no model)
- Stream requests get `stream_options.include_usage` injected so usage arrives in the final SSE frame
- `record_usage` never propagates DB errors (traffic > accounting)
- Response headers `content-length/content-encoding/transfer-encoding/connection` are dropped; stream uses `aiter_bytes` (gzip already decoded)
- Deleting a provider CASCADE-deletes its `llm_usage` rows (migration 0016)

## Failure hotspots
<!-- generated, verify -->
- **Stream usage rows silently lost** — the reason `_record_usage_bg` exists (CancelledError vs `except Exception`). Do not move it back into an awaited `finally`.
- **Groq in-stream errors** — provider returns HTTP 200, opens the stream, then emits an error frame (e.g. tool-call validation). Caught only via `extract_stream_error` on the tail, not by HTTP status.
- **Tool routing loop under Tool Search** — a weak model wraps a *direct* tool in `tool_call` → Hermes replies "not a deferrable tool" → loop. `_inject_routing_contract` is the mitigation; if Hermes changes its direct/deferred tool split the contract adapts from the real `tools` list.
- **Groq tool validation** — Groq rejects tool calls whose name is absent from `request.tools`; in chat mode Hermes prefixes tool names `mcp__tgchan__<name>` (SOUL tells the model to use exact names). The `[proxy]` log line prints the actual tool list for this diagnosis.
- **Wrong token cap key** — sending `max_tokens` to opencode/groq errors out; must go through `_apply_token_cap`.
- **All providers unavailable** → 502 with joined per-provider errors; no providers configured at all → 503. STT: empty speech chain → 503 (no chat fallback — feature is "via a speech provider only if one is connected"); all speech candidates failing → 502.
- **STT usage has no tokens** — ASR rows carry null token counts, so the /usage dashboard shows request/latency only for speech. Don't treat missing tokens as a bug.
- **Model listing** — `list_models(..., category="chat")`. For chat: non-chat models (embeddings/tts/whisper/moderation/deep-research/…) filtered by id substring; Gemini uses native `/models` (`generateContent` capability). For embedding: `_is_embedding` + `_EMBEDDING` allowlist keep only embedders; Gemini switches to `embedContent`; the generic branch gates on `_is_embedding` (OpenRouter-only filters like tools/expiration are skipped for embeddings, `_pricing_free`). For speech: `_is_speech` + `_SPEECH` allowlist (`whisper`/`distil-whisper`/`transcribe` id substring — no structural signal in `/models`); generic branch bypasses the OpenRouter-only filters, `free` via `_pricing_free` for openrouter/kilocode else True; **Gemini returns `[]` for `category="speech"`** (not a speech provider — guards stale rows). Per-type branches: `kilocode` flags free via pricing / `:free` suffix; `ollama_cloud` uses the generic `/v1/models` OpenAI-shape branch (all free).
- **Model cache staleness** — `GET .../models` returns the DB cache instantly (may be stale/empty on a brand-new provider until the scheduled `refresh` lands); `models_error` holds the last fetch failure while `models_cache` keeps the previous good list. UI must POST `.../models/refresh` to force-refresh.

## Related docs
- (see ARCHITECTURE.md module index: hermes, mcp)
- modules/indexing.md (consumes the embedding-category provider chain for RAG)
