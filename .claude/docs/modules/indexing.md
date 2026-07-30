# indexing (RAG vectorization + dedup)

## Purpose
Vectorizes the **titles** of `messages` (news) and **title + summary** of `posts` into Qdrant so the Hermes Agent can do
semantic (RAG) search — primarily for **dedup**: before drafting, the agent checks whether it already
proposed a similar item. One point per record (no chunking) keeps the embedding API load minimal, while
posts include summaries because title-only vectors miss same-event rewrites. A dedicated Procrastinate
`worker` container periodically scans records that lack an index under the current model, embeds their text, and upserts one point each into a
per-model Qdrant collection. Search is hybrid (ilike ∪ vector) and degrades to ilike-only when there is
no embedding provider / it is in cooldown / Qdrant is off — the vector path is never a hard dependency.

## Key files
- `backend/app/tasks/__init__.py` — Procrastinate `App` (`task_app`, `PsycopgConnector`) + task registration
- `backend/app/tasks/indexing.py` — periodic `index_news`; pure `_index_batch(...)`; `run_index_cycle`
- `backend/app/services/embeddings.py` — `get_embedding_provider(session, agent_key)` (per-agent stable
  primary), `get_embedding_providers` (unique primaries across all agents), `model_key`,
  `build_embedding_body` (merges provider `extra_params`), `embed_texts` (OpenAI `/embeddings`),
  `TEXT_SCHEMA_VERSION`
- `backend/app/services/vector_store.py` — qdrant-client wrapper (collection-per-model; `make_point`/
  `search`/`delete_by_object`; address hardcoded `qdrant:6333`)
- `backend/app/services/news_search.py` — `search_messages`/`search_posts` (pure hybrid) + `*_live`
- `backend/app/services/index_status.py` — read-only overview for the UI
- `backend/app/services/messages.py` — `search_by_text`, `get_messages_by_ids`, `list_to_index`,
  `count_to_index`, `_needs_index_clause` (indexed_by-based)
- `backend/app/services/posts.py` — `search_by_text`, `posts_by_ids`, `list_posts_to_index`,
  `count_posts_to_index`, `_posts_needs_index_clause`; `create_post` sets `title` from main source news
- `backend/app/models/indexing_run.py` — `indexing_runs` run-history table (migration 0021)
- `backend/app/models/message.py` / `post.py` — `indexed_by` (JSONB set), `embedded_at` (migration 0023)
- `backend/app/api/v1/admin_indexing.py` — `GET /admin/indexing` + `POST /admin/indexing/run` + `POST /admin/indexing/backfill-titles`
- `backend/app/schemas/indexing.py` — `IndexingOverviewOut`, `IndexingRunTrigger`, `BackfillResult`
- compose services `worker` + `qdrant`, volume `tgchan_qdrant`

## Entry points
- `index_news(timestamp)` — Procrastinate `@periodic(cron="* * * * *")` + `queueing_lock="index_news"`
- `run_index_cycle()` — scans **every distinct embedding model** needed by any registered agent
  (`get_embedding_providers`), running `_run_provider_cycle` per provider
- `_run_provider_cycle(session, provider)` — one provider's cycle (backlog-under-that-key check → provider
  gates → `_index_batch` → `indexing_runs` row)
- `_index_batch(session, *, embed, provider_type, model, key, ensure_collection, upsert, delete_by_object, batch)` → counters (pure I/O-injected core)
- `search_messages(session, *, query, statuses, limit, ranker=None)` → `list[Message]` (pure hybrid)
- `search_posts(session, *, query, statuses, limit, ranker=None)` → `list[Post]` (pure hybrid, dedup)
- `search_messages_live(session, *, query, statuses, agent_key, limit)` / `search_posts_live(...)` — hybrid
  with the real embedding ranker of that agent's primary provider (MCP consumers)
- `collection_name(provider_type, model, dims) → "news__<type>__<model>__<dims>"`
- `make_point(*, obj_type, obj_id, vector)`, `search(name, vec, *, obj_type, limit)`, `delete_by_object(name, obj_type, obj_id)`
- `model_key(provider) → "<provider_type>:<model>:<TEXT_SCHEMA_VERSION>"` — the `indexed_by` set key
  (text-composition version, currently `v2`, is part of the key)
- `embed_texts(client, provider, texts)`, `build_embedding_body(provider, texts)`
- `indexing_overview(session, *, runs_limit=50) → {status, runs}`
- HTTP: `GET /admin/indexing` → `IndexingOverviewOut`; `POST /admin/indexing/run` → `IndexingRunTrigger`; `POST /admin/indexing/backfill-titles` → `BackfillResult`

## Dependencies
- Queue: Procrastinate over Postgres (`settings.procrastinate_dsn`). Schema now lives in **Alembic**
  (migration 0022), NOT applied by the worker. Worker command: `python -m procrastinate
  --app=app.tasks.task_app worker` (no `schema --apply`).
- Vector DB: Qdrant (compose `qdrant:6333`, address hardcoded in `vector_store.py` — no env var, owner's
  decision); volume `tgchan_qdrant`
- Embedding provider(s): `llm-proxy` registry, **per-agent stable** `agent_primary_provider(category=
  "embedding")` (via `get_embedding_provider`); worker fans out over the unique set across all agents
  (`get_embedding_providers`) — NO quota rotation, one Qdrant collection per model (see modules/llm-proxy.md)
- External: OpenAI-compatible `/embeddings` of that provider (Ollama on host → `host.docker.internal`)
- DB: `messages` / `posts` (`indexed_by`, `embedded_at`, `posts.title`), `indexing_runs`
- Config: `index_batch_size` (50)

## Side effects
- DB writes: per processed row `indexed_by` gets the current model key appended (reassigned as a new list
  so SQLAlchemy detects the change) + `embedded_at` stamped; one `indexing_runs` row per non-empty cycle
  (`ok`/`error`) or one dedup'd `skipped` row per dry streak
- Qdrant writes: `ensure_collection` (lazy create, first non-empty batch), `delete_by_object` ALWAYS
  before each upsert (drop stale point), then `upsert` one title point per record
- External calls: `/embeddings` HTTP (query embedding on search; batch on indexing)

## Invariants / assumptions
- **Each agent uses its own stable primary embedding model** (`get_embedding_provider(session, agent_key)`
  → `agent_primary_provider(category="embedding")`, position-based, cooldown does NOT change it). The worker
  indexes the union of models needed by all agents (`get_embedding_providers`), one Qdrant collection per
  model, so the collection an agent's search queries always matches a collection the worker fills on
  model/dims.
- **Reindex tracking is a set, not a status**: `indexed_by` (JSONB `[provider_type:model, ...]`) on both
  `messages` and `posts`. "Needs (re)indexing" = the CURRENT model key ∉ the set (`_needs_index_clause`:
  empty set OR `NOT indexed_by @> [key]`). Switching embedding model → new key → everything reindexes;
  switching back → key already present → no duplicate work; a partial index under an old model self-heals
  because the periodic runs under the current model. Backlog is always counted under the current key.
- **Collection is deterministic per (provider_type, model, dims)** — different models never collide;
  `dims` comes from the actual first vector ("probe"); `ensure_collection` errors if an existing
  collection has a different dim (schema-name broken).
- **Point payload is `{obj_type: message|post, obj_id}` only — status is NOT stored.** Authoritative
  status is re-read from DB after search (`get_messages_by_ids` / `posts_by_ids`); rows whose status
  changed or that were deleted are dropped. `delete_by_object` runs before every upsert so a record never
  keeps a stale title vector.
- **Vector path is optional, never a hard failure**: no embedding provider / provider in cooldown
  (`provider_available` false) / Qdrant unreachable → the cycle records `skipped` (not `error`); search
  swallows Qdrant/embed errors → `[]` → ilike fallback.
- Indexing scope: news `pending`/`posted`; posts `draft`/`posted` with a non-null `title`. Post titles
  come from the main source news via `create_post` (migration 0023 `posts.title`); post vector text is
  capped `title + summary` and is schema-versioned in `embeddings.TEXT_SCHEMA_VERSION`.
- Point ids are random uuid4; `obj_id` in payload lets `delete_by_object` filter by it.
- Run history is our own projection table (`indexing_runs`); `posted_reindexed` column is reused for
  "posts indexed", `chunks` for "total points upserted".
- Worker uses `python -m procrastinate` (not the console script) so cwd `/app` is on `sys.path`.

## Failure hotspots
- Qdrant unreachable (native dev / tests without the container) silently disables vectors — expected, but
  "search works" ≠ "RAG works"; check the Индексация screen (qdrant online/offline, backlog, collection).
- Dim mismatch on collection reuse with a colliding name → `ensure_collection` raises; normal case is a
  NEW collection because model/dims differ.
- Provider `/embeddings` failures bubble up from `embed_texts` (raises) — caught in `run_index_cycle`
  (run status=error, only AFTER the health-check gates passed) and in `_vector_ids`/search (→ ilike).
- `_skip` writes at most one `skipped` row per dry streak (dedup on last run status) — do not remove that
  guard or the table fills with a `skipped` row every minute.
- Strict vLLM behind LiteLLM 400s on missing `encoding_format` → provide it via `extra_params`
  (`build_embedding_body` merges it; `model`/`input` are protected from override).

## Related docs
- modules/llm-proxy.md (stable primary embedding provider, categories)
- modules/mcp.md (`get_pending`/`get_posted` `query=`, hybrid `find_posts`)
- modules/frontend-admin.md (Индексация screen)
- features/rag-news-search.md
- decisions/procrastinate-qdrant-rag.md

## Третий тип объекта: письма (30.07.2026)
`_index_batch` индексирует ещё и `mail_messages` (`obj_type="mail"`), текст —
`mail_messages.index_text` (subject + первые 1000 символов тела: у письма одна тема почти
ничего не говорит). Механизм не менялся — тот же `indexed_by` как множество ключей моделей,
та же коллекция на модель, тот же ilike-фолбэк. Счётчик — `mail_indexed`.
