# llm-proxy

## Purpose
Own OpenAI-compatible proxy that Hermes always talks to (`model.base_url =
http://backend:8000/llmproxy/v1`). Forwards `chat/completions` to the first working real provider,
reshaping every request per that provider's docs, doing quota-aware failover and stream
passthrough. Doubles as the source of truth for provider quota: status/cooldown/remaining are
updated passively from real provider responses (no active polling needed for the proxy path). All
providers are managed from the admin UI (types, keys, order, reasoning, usage dashboard).

## Key files
- `backend/app/llm_proxy.py` — proxy core: `proxy_chat`, failover loop, SSE streaming, usage accounting
- `backend/app/api/llm_proxy_router.py` — `/llmproxy/v1/chat/completions` + `/models` stub
- `backend/app/api/v1/admin_llm.py` — provider CRUD, move, test, check, model listing, agent-config
- `backend/app/api/v1/admin_usage.py` — usage dashboard endpoints
- `backend/app/services/llm_adapt.py` — pure per-type request adaptation
- `backend/app/services/llm_providers.py` — CRUD, `ordered_candidates`, `provider_roles`, `build_agent_config`
- `backend/app/services/provider_types.py` — type registry (single source of truth), `token_param`, `PROTECTED_BODY_KEYS`
- `backend/app/services/quota.py` — `parse_probe`, `parse_chat_content`, duration parsing
- `backend/app/services/llm_usage.py` — usage extraction (incl. stream tail) + record + aggregates
- `backend/app/services/llm_models.py` — per-type chat-model listing
- `backend/app/quota_monitor.py` — background probe + live provider test
- `backend/app/models/llm_provider.py`, `backend/app/models/llm_usage.py`
- migrations 0013 (llm_usage) · 0014 (error_detail) · 0015 (provider_type/extra_params) · 0016 (FK CASCADE) · 0017 (request_body/response_body)

## Entry points
- `proxy_chat(body: dict) → Response | StreamingResponse` — the whole proxy (POST /llmproxy/v1/chat/completions)
- `adapt_request(body, *, model, max_tokens, provider_type, reasoning_effort, extra_params) → dict` (pure)
- `ordered_candidates(providers, now) → list[LlmProvider]` — real failover order (also drives UI roles)
- `provider_roles(providers, now) → {id: (role, index)}` — primary/fallback/no_key/disabled for UI
- `build_agent_config(providers, now) → AgentConfig` — resolved primary+fallbacks+revision (internal hermes sync)
- `parse_probe(status_code, headers, body_text, now) → dict` — response → status/cooldown/remaining
- `extract_usage` / `extract_stream_usage(tail)` / `extract_stream_error(tail)` (pure)
- `record_usage(**kw)` — fire-and-forget usage row (never raises)
- admin routes: `GET/POST/PATCH/DELETE /admin/llm-providers`, `POST .../{id}/{move,check,test}`,
  `GET /admin/llm-provider-types`, `POST /admin/llm-provider-types/{type}/models`,
  `GET /admin/llm-providers/{id}/models`, `GET /admin/agent-config`
- usage routes: `GET /admin/llm-usage?period=&source=&recent_limit=`, `GET /admin/llm-usage/{id}`

## Dependencies
- Service: real LLM providers (Gemini / OpenRouter / Groq / OpenCode Zen / Ollama local / Ollama Cloud / KiloCode / any OpenAI-compat)
- Consumer: Hermes Agent (points its custom provider at this proxy)
- DB: tables `llm_providers`, `llm_usage`
- HTTP: shared `httpx.AsyncClient` in `llm_proxy` (connect 10s / read 300s — long streams)
- Ollama reached via `host.docker.internal` (backend has `extra_hosts: host-gateway` in compose)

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
- PATCH model / POST check / POST test trigger a live quota probe against the provider (burns a tiny bit of quota)

## Invariants / assumptions
<!-- generated, verify -->
- Failover is **until first response byte** (HTTP 200 or a returned status); an already-streaming 200 is committed and not retried even if it later carries an in-stream error frame
- Type registry (`provider_types.REGISTRY`) is the single source of truth for provider types: `gemini | openrouter | groq | opencode | ollama` (local, no key) `| ollama_cloud` (base `https://ollama.com/v1`, needs key) `| kilocode` (base `https://api.kilo.ai/api/gateway`, needs key) `| openai_compat` (editable base_url + extra_params). Adding a type = registry entry + `ProviderTypeId` Literal in `schemas/llm_provider.py` + optional listing branch in `llm_models.py`; the add-provider form is data-driven from `GET /admin/llm-provider-types`
- `infer_type` (base_url → type) checks `ollama.com` **before** local `ollama` and `kilo.ai` before generic — both cloud hosts contain the substring "ollama"/generic, so order matters
- `provider_type` is immutable after create; for fixed types `base_url` is registry-owned (client value ignored / 422 on PATCH)
- `extra_params` allowed only for `openai_compat`; `PROTECTED_BODY_KEYS` (model/messages/stream/tools/tool_choice/stream_options) can never be overridden — enforced both at schema validation and at merge in `adapt_request`
- Output cap key is chosen by the type's `token_param`: opencode/groq → `max_completion_tokens` (max_tokens breaks/deprecated), others → `max_tokens`; incoming `max_tokens` is always relocated to the right key
- Reasoning: strip everything Hermes added, then set the per-type form — Gemini top-level `reasoning_effort` (none disables), OpenRouter object `reasoning:{effort}`, Groq only for reasoning models (+`reasoning_format: hidden` with tools unless gpt-oss); `off` → send nothing
- Ollama has `needs_key=false` → no `Authorization` header (`auth_headers` returns {})
- Chain order is server-owned: `ordered_candidates` = enabled + has-key + base_url + model, sorted by `position`, available (not error/cooldown) first; `provider_roles`/UI derive from the same function
- Position assigned by server (create → max+1); reordering only via atomic `POST /{id}/move` (swap + resequence 0..n-1)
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
- **All providers unavailable** → 502 with joined per-provider errors; no providers configured at all → 503.
- **Model listing** — non-chat models (embeddings/tts/whisper/moderation/deep-research/…) are filtered by id substring; Gemini uses the native `/models` endpoint (OpenAI-compat listing lacks capability flags; deprecated models 404 on call). Per-type branches in `llm_models.py`: `kilocode` flags free via pricing / `:free` suffix (OpenRouter-style but no `supported_parameters` → no tools filter); `ollama_cloud` uses the generic `/v1/models` OpenAI-shape branch (all free). Both are OpenAI-compatible: proxy posts to base + `/chat/completions`, reasoning goes through the generic `llm_adapt` branch (top-level `reasoning_effort`; KiloCode reasoning undocumented → off by default).

## Related docs
- (see ARCHITECTURE.md module index: hermes, mcp)
