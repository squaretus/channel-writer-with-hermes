# RAG stack: Procrastinate worker + Qdrant, collection-per-model

## Problem
The agent needed semantic search over the news feed, which requires: (1) a background pipeline to embed
messages continuously without blocking the API/listener, and (2) a vector store to query. Two sub-questions:
which task queue, which vector store, and how to handle multiple/changing embedding models (different
dimensions) without corrupting the index.

## Decision
- **Background jobs → Procrastinate** (Postgres-backed queue), running in a dedicated `worker` container
  built from the same backend image. The indexer is a periodic task (every minute). Procrastinate applies
  its own queue schema (`procrastinate schema --apply`); it is NOT tracked in Alembic.
- **Vector store → Qdrant** (compose service, no external port; backend/mcp/worker reach it over the
  compose network).
- **One Qdrant collection per (provider_type, model, dims)** — `collection_name()` builds a deterministic
  name including the vector dimension. Search embeds the query with the current primary embedding provider
  and searches only that provider's collection.
- **ilike fallback is first-class**: no embedding provider or Qdrant off → hybrid search degrades to
  ilike-only; the indexer records `skipped` runs. Nothing hard-depends on the vector path.

## Reasoning
- Procrastinate keeps everything on Postgres (already present) — no new broker (Redis/RabbitMQ), same DB
  transactions, matches the neighbouring blik-server reference. The listener stays a separate long-lived
  process (persistent Telethon connections don't fit a job model); the worker is the first Procrastinate task.
- Qdrant is the reference from the neighbouring `rag_bot` (`qdrant_service`) — proven, simple client,
  payload filtering by status.
- Collection-per-model avoids the classic failure of mixing vectors of different dimensions/semantics in
  one collection. Embedding models are user-selectable and can change; a shared collection would break on
  a dim change and mix incomparable vectors. Deterministic names make (re)indexing idempotent, and
  cross-model recall gaps (query embedded by model B can't match model A's collection) are acceptable
  because ilike still covers them.
- Keeping the queue schema out of Alembic avoids coupling our migrations to Procrastinate internals; the
  worker self-provisions idempotently.

## Consequences
- Extra containers (`worker`, `qdrant`) and volume (`tgchan_qdrant`) to run/operate.
- Switching embedding models leaks the old collection (not GC'd) and doesn't migrate old vectors; new
  scans reindex into the new collection, ilike bridges the gap meanwhile.
- Query-time recall is limited to the current model's collection — intentional trade-off for correctness
  over completeness; ilike backstops it.
- Procrastinate schema lives outside Alembic → a fresh DB needs the worker to run `schema --apply` before
  jobs work (encoded in the worker's compose command).
- Reindex bookkeeping (`messages.embedded_status`, delete-then-upsert on pending→posted) is required to
  avoid stale title vectors; this logic lives in `_index_batch`.
