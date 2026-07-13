# indexing (RAG news vectorization)

## Purpose
Vectorizes the `messages` feed into Qdrant so the Hermes Agent can do semantic (RAG) search over
news, on top of plain ilike. A dedicated Procrastinate worker container periodically scans messages
that need (re)indexing, embeds them with the active embedding provider, and upserts points into a
per-model Qdrant collection. Search is a hybrid (ilike ∪ vector) that degrades to ilike-only when
there is no embedding provider / Qdrant is off — the vector path is never a hard dependency.

## Key files
- `backend/app/tasks/__init__.py` — Procrastinate `App` (`task_app`, `PsycopgConnector`) + task registration
- `backend/app/tasks/indexing.py` — periodic `index_news` task; pure `_index_batch(...)`; `run_index_cycle`
- `backend/app/services/chunking.py` — PURE recursive text splitter (`chunk_text`), no deps
- `backend/app/services/embeddings.py` — `get_embedding_provider`, `embed_texts` (OpenAI `/embeddings`)
- `backend/app/services/vector_store.py` — qdrant-client wrapper (collection-per-model, ensure/upsert/search/delete)
- `backend/app/services/news_search.py` — `search_messages` (pure hybrid + injectable ranker), `search_messages_live`
- `backend/app/services/index_status.py` — read-only overview for the UI
- `backend/app/services/messages.py` — `search_by_text`, `get_messages_by_ids`, `list_to_index`, `count_to_index`, `_needs_index_clause`
- `backend/app/models/indexing_run.py` — `indexing_runs` run-history table (migration 0021)
- `backend/app/models/message.py` — `embedded_at`/`embedded_status`/`embed_model` columns (migration 0021)
- `backend/app/api/v1/admin_indexing.py` — `GET /admin/indexing` (overview)
- `backend/app/schemas/indexing.py` — `IndexingOverviewOut`
- compose services `worker` + `qdrant`, volume `tgchan_qdrant`

## Entry points
- `index_news(timestamp)` — Procrastinate `@periodic(cron="* * * * *")` + `queueing_lock="index_news"` (worker)
- `run_index_cycle()` — one scan cycle (prod wiring: backlog check → provider → `_index_batch`)
- `_index_batch(session, *, embed, provider_type, model, ensure_collection, upsert, delete_by_message, batch)` → counters (pure I/O-injected core)
- `search_messages(session, *, query, statuses, limit, ranker=None)` → `list[Message]` (pure hybrid)
- `search_messages_live(session, *, query, statuses, limit)` → hybrid with the real embedding ranker (used by MCP `get_pending`/`get_posted` `query=`)
- `collection_name(provider_type, model, dims) → "news__<type>__<model>__<dims>"`
- `embed_texts(client, provider, texts) → list[list[float]]`
- `chunk_text(text, *, target=1200, overlap=150) → list[str]`
- `indexing_overview(session, *, runs_limit=50) → {status, runs}`
- HTTP: `GET /admin/indexing` → `IndexingOverviewOut`

## Dependencies
- Queue: Procrastinate over Postgres (`settings.procrastinate_dsn` = libpq conninfo, psycopg3 binary).
  The worker applies its own queue schema (`procrastinate schema --apply`) — NOT in Alembic.
- Vector DB: Qdrant (compose `qdrant:6333`, address hardcoded in `vector_store.py` — no env var); volume `tgchan_qdrant`
- Embedding provider: `llm-proxy` registry, `ordered_candidates(category="embedding")[0]` (see modules/llm-proxy.md)
- External: OpenAI-compatible `/embeddings` of the active provider (Ollama on host → `host.docker.internal`)
- DB: `messages` (`embedded_*` columns), `indexing_runs`
- Config: `index_batch_size` (50). Qdrant address is a `vector_store.py` constant (`qdrant:6333`), not config.

## Side effects
- DB writes: `messages.embedded_at/embedded_status/embed_model` stamped per processed row (even empty-text
  rows, so they aren't rescanned every minute); one `indexing_runs` row per non-empty cycle
- Qdrant writes: `ensure_collection` (lazy create, first non-empty batch), `upsert` points, `delete_by_message`
  when a `posted` row was previously indexed as `pending` (title point removed before chunk upsert)
- External calls: `/embeddings` HTTP to the active provider (query embedding on search; batch on indexing)

## Invariants / assumptions
- **Collection is deterministic per (provider_type, model, dims)** — different embedding models never
  collide; `dims` comes from the actual first vector ("probe"), and `ensure_collection` errors if the
  existing collection has a different dim (schema-name broken). Search embeds the query with the CURRENT
  primary embedding provider and searches ITS collection only — cross-model recall is covered by ilike.
- **Vector path is optional, never a hard failure**: no embedding provider → the vector branch is skipped
  (index run `skipped`); Qdrant unreachable (native dev / tests without the container) is swallowed by
  try/except in `search()`/`_live_ranker`/`index_status` → `[]`/`qdrant_ok=false` → ilike fallback.
- Indexing scope is `pending`/`posted` only (archive/rejected not searched). `pending` → 1 title vector
  (`kind=title`, title/text trimmed to 500 chars); `posted` → chunks of full text (`kind=chunk`).
  `_needs_index_clause`: never indexed OR became `posted` while still embedded as `pending` (reindex).
- Point ids are random uuid4; the `message_id` lives in payload (so `delete_by_message` filters by it).
- Hybrid ordering: vector hits first (by score), then ilike-only; dedup by id. The AUTHORITATIVE status
  is re-read from DB (`get_messages_by_ids`) — Qdrant payload status is only a hint; rows whose status
  changed or that were deleted are dropped.
- Run history is our own projection table (`indexing_runs`), not a read of internal `procrastinate_jobs`.
- Worker uses `python -m procrastinate` (not the console script) so cwd `/app` is on `sys.path` and
  `app.tasks` imports. Model changes do NOT auto-reindex (embed_model is informational).
- `changelog`: listener stays a separate long-lived process (NOT a Procrastinate job) — this worker is
  the first/only Procrastinate task.

## Failure hotspots
- Qdrant unreachable (native dev / tests without the container) silently disables vectors — expected, but
  means "search works" ≠ "RAG works"; check the Индексация screen (qdrant online/offline, backlog, collection).
- Dim mismatch on collection reuse after switching embedding models with a colliding name → `ensure_collection`
  raises; normal case is a NEW collection because model/dims differ.
- Provider `/embeddings` failures bubble up from `embed_texts` (raises) — caught in `run_index_cycle`
  (run status=error) and in `_live_ranker`/`search_messages` (→ ilike fallback), never crashing the worker.
- `run_index_cycle` writes at most one `skipped` row per dry streak (dedup on last run status) — do not
  remove that guard or the table fills with a `skipped` row every minute.

## Related docs
- modules/llm-proxy.md (embedding provider chain)
- modules/mcp.md (`get_pending`/`get_posted` `query=`)
- modules/frontend-admin.md (Индексация screen)
- features/rag-news-search.md
- decisions/procrastinate-qdrant-rag.md
