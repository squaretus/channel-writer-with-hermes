# RAG news search (Qdrant + Procrastinate worker) — title-only + dedup

## Goal
Give the Hermes Agent semantic search over the news feed and its own posts (not just ilike substring),
primarily so it can **dedup** before drafting — check whether a similar item was already proposed. The
current design is TITLE-ONLY (was chunk-based): vectorize only the title of each news item and post, one
point per record, minimizing embedding-API load.

## Scope
Indexing subsystem (`app/tasks/`, `services/{embeddings,vector_store,news_search,index_status}.py`,
`models/indexing_run.py`, migrations 0021–0023), Qdrant + Procrastinate worker in compose, MCP tool
changes (`get_pending`/`get_posted` `query`; hybrid `find_posts`), backend `GET /admin/indexing` +
`POST /admin/indexing/run`, frontend Индексация screen. See modules/indexing.md for design details.

## Changes (current title-only + dedup redesign)
- Removed: `app/services/chunking.py` (chunking dropped entirely); `messages.embedded_status`/`embed_model`
  columns; the standalone provider `/check` route; `test_chunking`.
- Added:
  - `posts.title` column (migration 0023) — set from the main source news title in `create_post`; posts
    are now indexed too (dedup over past drafts/published)
  - `indexed_by` JSONB set (`[provider_type:model]`) on `messages` AND `posts` (migration 0023) — replaces
    the old embedded_status/embed_model; "needs (re)index" = current model key ∉ the set
  - `embeddings.model_key(provider)` = `provider_type:model`; `embeddings.build_embedding_body` merges
    provider `extra_params` (protected `model`/`input`) so `encoding_format='float'` reaches strict vLLM
    behind LiteLLM
  - `vector_store` payload is now `{obj_type, obj_id}` (status not stored); `make_point`/`search(obj_type=)`/
    `delete_by_object`; qdrant-client 1.14+ `query_points`
  - `news_search.search_posts`/`search_posts_live`; `posts.search_by_text` (ilike title/summary/text/topics)
  - `POST /admin/indexing/run` (manual run: defer to Procrastinate queue, same lock; `AlreadyEnqueued` →
    "уже запланировано"); `IndexingRunTrigger` schema
  - Migration 0022: Procrastinate queue schema moved INTO Alembic (idempotent — skips if
    `procrastinate_jobs` already exists from an old `schema --apply` worker)
- Modified:
  - `get_embedding_provider` now returns the STABLE primary (`primary_provider(category="embedding")`,
    position-based, no quota rotation) → indexing and search always share the model/collection
  - `run_index_cycle`: provider-in-cooldown (`provider_available` false) now records `skipped`, not `error`
  - Worker command dropped `schema --apply` → `python -m procrastinate --app=app.tasks.task_app worker`
  - MCP `find_posts` is now HYBRID (vector + ilike over posts, drafts+published, `include_drafts`)

## Risks
- No embedding provider / provider in cooldown / Qdrant off → vector path silently disabled; search falls
  back to ilike (expected, but "search works" hides that RAG is inactive — check Индексация screen).
- Switching embedding models creates a NEW per-(provider,model,dims) collection; the old one is not GC'd;
  new scans reindex into the new collection (backlog recomputed under the new key), ilike bridges meanwhile.
- Migration 0022 must stay idempotent — an environment where the old worker already ran `schema --apply`
  would fail on non-`IF NOT EXISTS` DDL otherwise.
- `create_post` must set `title` or the post is never indexed (title-null posts are excluded from scope).

## How to test
- [ ] `docker compose up -d --build` brings up `qdrant` + `worker`; `alembic upgrade head` provisions the
      Procrastinate schema (0022); worker just polls (no schema apply)
- [ ] With an embedding provider on «Провайдеры», Индексация screen shows model/provider, Qdrant online,
      backlog decreasing, collection name + dims card, and `indexing_runs` history (paginated)
- [ ] «Запустить сейчас» defers a run; second click while queued → "уже запланировано"
- [ ] With no provider / provider in cooldown, search still returns ilike hits; runs are `skipped` (one row)
- [ ] `get_pending(query=...)` / `get_posted(query=...)` / `find_posts(query=...)` return relevant items best-first
- [ ] Switching embedding model reindexes everything; switching back does not duplicate points
- [ ] backend: `test_indexing`, `test_vector_store`, `test_news_search`, `test_embeddings`,
      `test_post_memory`, `test_posts_sources` (test_chunking removed) — 369 passed

## Related modules
- modules/indexing.md
- modules/mcp.md
- modules/llm-proxy.md
- modules/frontend-admin.md
