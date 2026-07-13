# RAG stack: Procrastinate worker + Qdrant, title-only, collection-per-model

## Problem
The agent needed semantic search over the news feed — mainly to **dedup** before drafting — which
requires (1) a background pipeline to embed records continuously without blocking the API/listener, and
(2) a vector store to query. Sub-questions: which task queue, which vector store, what to embed, how to
handle multiple/changing embedding models (different dimensions) without corrupting the index, and how to
keep indexing and search on the same model.

## Decision
- **Background jobs → Procrastinate** (Postgres-backed queue) in a dedicated `worker` container built
  from the backend image. The indexer is a periodic task (every minute). The queue schema lives in
  **Alembic** (migration 0022, idempotent), NOT applied by the worker anymore; worker command is
  `python -m procrastinate --app=app.tasks.task_app worker`.
- **Vector store → Qdrant** (compose service, no external port, address hardcoded `qdrant:6333`).
- **TITLE-ONLY embedding**: one point per record — the title of each news item AND each post. No chunking
  (`chunking.py` deleted). The use case is dedup/recall of *what topic was seen*, not full-text QA.
- **One Qdrant collection per (provider_type, model, dims)** — deterministic `collection_name()`.
- **Stable primary embedding provider owns the collection**: `primary_provider(category="embedding")` by
  position, WITHOUT quota rotation. Indexing and search both use it → they always agree on the collection.
- **Reindex tracking is a set (`indexed_by`), not a status**: JSONB `[provider_type:model]` on messages
  and posts. "Needs (re)index" = current key ∉ set.
- **ilike fallback is first-class**: no provider / provider in cooldown / Qdrant off → hybrid degrades to
  ilike-only; the indexer records `skipped` runs.

## Reasoning
- Procrastinate keeps everything on Postgres (already present) — no new broker, matches the neighbouring
  blik-server reference. The listener stays a separate long-lived process; the worker is the first
  Procrastinate task. Moving the schema into Alembic (0022) makes `alembic upgrade head` a reproducible
  full-DB state (blik-server 008 pattern); idempotence guards against an old `schema --apply` worker.
- Qdrant is the reference from the neighbouring `rag_bot` (`qdrant_service`) — proven, simple client.
- **Title-only over chunking**: the goal is dedup ("did I already propose this?"), which title similarity
  answers well; chunking multiplied points and embedding-API load for little benefit at this scale.
- **Stable primary (no quota rotation) for embeddings**: if a cooldown could switch the embedding model,
  search would query a different collection than the one the worker filled → recall silently breaks.
  Pinning the collection owner to a position-based primary keeps index and query on the same model.
- **Set-based tracking** makes model switches self-consistent: new model → new key → full reindex;
  switching back is free (key already present); partial indexing under an old model self-heals because the
  periodic always runs under the current key. A single status column could not express "indexed under A
  but not B".
- Collection-per-model avoids mixing incomparable dimensions/semantics; deterministic names make
  reindexing idempotent; cross-model recall gaps are acceptable because ilike backstops them.
- Payload holds only `{obj_type, obj_id}`; status is volatile, so it is re-read from DB after search
  instead of being stored (and going stale) in Qdrant.

## Consequences
- Extra containers (`worker`, `qdrant`) and volume (`tgchan_qdrant`) to run/operate.
- Switching embedding models leaks the old collection (not GC'd) and doesn't migrate old vectors; new
  scans reindex into the new collection, ilike bridges the gap meanwhile.
- Query-time recall is limited to the current model's collection — intentional trade-off; ilike backstops.
- Title-only means body-only matches are not vectorized — acceptable for a dedup use case; full-text
  search stays on ilike.
- Procrastinate schema in Alembic must remain idempotent to coexist with any DB an old worker provisioned.
- Reindex bookkeeping (`indexed_by` set append, delete-then-upsert before each point) lives in
  `_index_batch`; the stable-primary rule lives in `embeddings.get_embedding_provider`.
