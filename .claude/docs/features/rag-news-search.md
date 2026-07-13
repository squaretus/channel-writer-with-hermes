# RAG news search (Qdrant + Procrastinate worker) + draft-by-id

## Goal
Give the Hermes Agent semantic search over the news feed (not just ilike substring), so it can find
related past/pending items and posts when composing. Add a way to fetch a specific draft by id
(previously only the latest draft was reachable).

## Scope
New indexing subsystem (`app/tasks/`, `services/{chunking,embeddings,vector_store,news_search,index_status}.py`,
`models/indexing_run.py`, migration 0021), Qdrant + Procrastinate worker in compose, MCP tool changes
(`get_pending`/`get_posted` gain `query`; new `get_draft`), backend `GET /admin/indexing`, frontend
Индексация screen. See modules/indexing.md for the design details.

## Changes
- Added:
  - Infra: compose services `qdrant` (qdrant/qdrant) + `worker` (backend image, `python -m procrastinate
    --app=app.tasks.task_app worker`), volume `tgchan_qdrant`, deps procrastinate/qdrant-client/psycopg[binary]
    (Dockerfile + pyproject), `index_batch_size` config + `settings.procrastinate_dsn` (Qdrant address
    `qdrant:6333` is a `vector_store.py` constant, no env var)
  - `app/tasks/` — Procrastinate app + periodic indexer `index_news` (every minute); pure `_index_batch`
  - Services `chunking` / `embeddings` / `vector_store` / `news_search` / `index_status`
  - Migration 0021: `messages.embedded_at/embedded_status/embed_model` + `indexing_runs` table
  - `messages.py`: `search_by_text`, `get_messages_by_ids`, `list_to_index`, `count_to_index`
  - MCP: `get_draft(draft_id)` tool; shared `_draft_dict` helper in `app/mcp/helpers.py`
  - Backend `GET /admin/indexing` (`admin_indexing.py` + `schemas/indexing.py`)
  - Frontend `app/indexing/page.tsx` + sidebar entry + `api.getIndexing` + types
- Modified:
  - `get_pending`/`get_posted` accept optional `query` → hybrid search (best first; `get_pending`
    ignores offset and returns `has_more=false` when `query` is set)
  - `get_latest_draft` refactored onto shared `_draft_dict` (stays latest-only)
  - Embedding provider chain (`ordered_candidates(category="embedding")`) is now REALLY consumed (was
    UI-only groundwork)
- Removed: none

## Risks
- No embedding provider / Qdrant off → vector path silently disabled; search falls back to ilike
  (expected, but "search works" hides that RAG is inactive — check Индексация screen).
- Switching embedding models creates a NEW per-(provider,model,dims) collection; the old one is not
  garbage-collected and old vectors are not migrated (recall covered by ilike + reindex on new scans).
- Worker must apply its own Procrastinate schema (`schema --apply`) before serving — it's not in Alembic.
- `posted` reindex must delete the old `pending` title point first, or a message keeps a stale title vector.

## How to test
- [ ] `docker compose up -d --build` brings up `qdrant` + `worker`; worker log shows schema applied then polling
- [ ] With an embedding provider configured on «Провайдеры», Индексация screen shows model/provider,
      Qdrant online, backlog decreasing, a collection name, and `indexing_runs` history rows
- [ ] With no embedding provider, search still returns ilike hits; runs are `skipped` (one row only)
- [ ] `get_pending(query=...)` / `get_posted(query=...)` return relevant items, best first
- [ ] `get_draft(draft_id)` returns the same shape as `get_latest_draft`; bad/foreign/non-draft id → `ok:false`
- [ ] backend: `test_chunking`, `test_vector_store`, `test_embeddings`, `test_news_search`, `test_indexing`,
      `test_mcp_get_draft`

## Related modules
- modules/indexing.md
- modules/mcp.md
- modules/llm-proxy.md
- modules/frontend-admin.md
