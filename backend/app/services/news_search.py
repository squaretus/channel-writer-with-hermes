"""Гибрид-поиск новостей: ilike (Postgres) + вектор (Qdrant/RAG). Вектор недоступен (нет
embedding-провайдера / Qdrant выключен / ошибка) → только ilike (ФОЛБЭК).

`search_messages` — чистая оркестрация с инъекцией `ranker` (для тестов). `search_messages_live` —
продовая обвязка (эмбед запроса текущим провайдером → Qdrant текущей коллекции)."""
from __future__ import annotations

import uuid
from typing import Awaitable, Callable

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.message import Message
from . import embeddings, vector_store
from . import messages as messages_svc

# ranker: (query, statuses, limit) -> [(message_id, score)] — вектор-кандидаты, лучшие первыми.
Ranker = Callable[[str, list[str], int], Awaitable[list[tuple[uuid.UUID, float]]]]


async def search_messages(
    session: AsyncSession, *, query: str, statuses: list[str], limit: int = 10,
    ranker: Ranker | None = None,
) -> list[Message]:
    """ilike ∪ вектор, дедуп по id. Вектор-попадания идут первыми (по score), затем ilike-only.
    Актуальный статус берём из БД (Qdrant payload — подсказка; удалённые/сменившие статус отсеиваются)."""
    q = (query or "").strip()
    if not q:
        return []

    ordered: list[Message] = []
    seen: set[uuid.UUID] = set()

    if ranker is not None:
        try:
            pairs = await ranker(q, statuses, limit)
        except Exception:
            pairs = []
        if pairs:
            mmap = await messages_svc.get_messages_by_ids(session, [mid for mid, _ in pairs])
            for mid, _score in pairs:  # pairs уже отсортированы по релевантности
                m = mmap.get(mid)
                if m is not None and m.status in statuses and mid not in seen:
                    ordered.append(m)
                    seen.add(mid)

    ilike_hits = await messages_svc.search_by_text(session, query=q, statuses=statuses, limit=limit)
    for m in ilike_hits:
        if m.id not in seen:
            ordered.append(m)
            seen.add(m.id)

    return ordered[:limit]


async def _live_ranker(session: AsyncSession, query: str, statuses: list[str], limit: int
                       ) -> list[tuple[uuid.UUID, float]]:
    """Продовый ranker: эмбед запроса текущим embedding-провайдером → поиск в коллекции его модели.
    Любая проблема (нет провайдера / Qdrant недоступен / ошибка) → [] (уходим на ilike)."""
    provider = await embeddings.get_embedding_provider(session)
    if provider is None:
        return []
    try:
        async with httpx.AsyncClient() as client:
            vecs = await embeddings.embed_texts(client, provider, [query])
    except Exception:
        return []
    if not vecs or not vecs[0]:
        return []
    vec = vecs[0]
    name = vector_store.collection_name(provider.provider_type, provider.model, len(vec))
    hits = await vector_store.search(name, vec, statuses=statuses, limit=limit)
    out: list[tuple[uuid.UUID, float]] = []
    for h in hits:
        mid = (h.payload or {}).get("message_id")
        if mid:
            try:
                out.append((uuid.UUID(mid), h.score))
            except ValueError:
                continue
    return out


async def search_messages_live(
    session: AsyncSession, *, query: str, statuses: list[str], limit: int = 10
) -> list[Message]:
    """Гибрид-поиск с реальным вектор-ranker'ом (для MCP-тулов get_pending/get_posted)."""
    async def ranker(q: str, st: list[str], lim: int):
        return await _live_ranker(session, q, st, lim)

    return await search_messages(session, query=query, statuses=statuses, limit=limit, ranker=ranker)
