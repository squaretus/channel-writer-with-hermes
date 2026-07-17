"""Гибрид-поиск: ilike (Postgres) + вектор (Qdrant/RAG) по заголовкам. Вектор недоступен (нет
embedding-провайдера / Qdrant / ошибка) → только ilike (ФОЛБЭК). Работает и по новостям (obj_type=
message), и по постам (obj_type=post) — последнее для ДЕДУПА (агент проверяет, не предлагал ли уже).

`search_messages`/`search_posts` — чистая оркестрация с инъекцией `ranker` (тесты). `*_live` — прод."""
from __future__ import annotations

import uuid
from typing import Awaitable, Callable

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import HermesInstance
from ..models.message import Message
from ..models.post import Post
from . import embeddings, vector_store
from . import messages as messages_svc
from . import posts as posts_svc

Ranker = Callable[[str, int], Awaitable[list[tuple[uuid.UUID, float]]]]


def _merge(vector_objs: list, ilike_objs: list, limit: int) -> list:
    """Вектор-попадания первыми, затем ilike-only; дедуп по id."""
    ordered: list = []
    seen: set[uuid.UUID] = set()
    for o in list(vector_objs) + list(ilike_objs):
        if o.id not in seen:
            ordered.append(o)
            seen.add(o.id)
    return ordered[:limit]


async def search_messages(
    session: AsyncSession, *, query: str, statuses: list[str], limit: int = 10,
    ranker: Ranker | None = None,
) -> list[Message]:
    """Новости: ilike ∪ вектор. Актуальный статус — из БД (payload не храним; сменившие статус/удалённые
    отсеиваются)."""
    q = (query or "").strip()
    if not q:
        return []
    vector_objs: list[Message] = []
    if ranker is not None:
        try:
            pairs = await ranker(q, limit)
        except Exception as e:  # noqa: BLE001 — деградация до ilike, но не молча
            print(f"[news_search] вектор-поиск новостей недоступен, фолбэк на ilike: {e}")
            pairs = []
        if pairs:
            mmap = await messages_svc.get_messages_by_ids(session, [i for i, _ in pairs])
            vector_objs = [mmap[i] for i, _ in pairs if i in mmap and mmap[i].status in statuses]
    ilike = await messages_svc.search_by_text(session, query=q, statuses=statuses, limit=limit)
    return _merge(vector_objs, ilike, limit)


async def search_posts(
    session: AsyncSession, *, query: str, statuses: list[str], limit: int = 10,
    ranker: Ranker | None = None,
) -> list[Post]:
    """Посты (дедуп): ilike ∪ вектор по заголовкам черновиков/опубликованных."""
    q = (query or "").strip()
    if not q:
        return []
    vector_objs: list[Post] = []
    if ranker is not None:
        try:
            pairs = await ranker(q, limit)
        except Exception as e:  # noqa: BLE001 — деградация до ilike, но не молча
            print(f"[news_search] вектор-поиск постов недоступен, фолбэк на ilike: {e}")
            pairs = []
        if pairs:
            pmap = await posts_svc.posts_by_ids(session, [i for i, _ in pairs])
            vector_objs = [pmap[i] for i, _ in pairs if i in pmap and pmap[i].status in statuses]
    ilike = await posts_svc.search_by_text(session, query=q, statuses=statuses, limit=limit)
    return _merge(vector_objs, ilike, limit)


async def _vector_ids(
    session: AsyncSession, query: str, obj_type: str, limit: int, agent_key: HermesInstance
                      ) -> list[tuple[uuid.UUID, float]]:
    """Эмбед запроса стабильным основным провайдером → поиск точек obj_type в коллекции его модели.
    Любая проблема → [] (уходим на ilike)."""
    provider = await embeddings.get_embedding_provider(session, agent_key)
    if provider is None:
        return []
    try:
        async with httpx.AsyncClient() as client:
            vecs = await embeddings.embed_texts(client, provider, [query])
    except Exception as e:  # noqa: BLE001 — деградация до ilike, но не молча
        print(f"[news_search] эмбеддинг запроса не удался ({obj_type}), фолбэк на ilike: {e}")
        return []
    if not vecs or not vecs[0]:
        return []
    vec = vecs[0]
    name = vector_store.collection_name(provider.provider_type, provider.model, len(vec))
    hits = await vector_store.search(name, vec, obj_type=obj_type, limit=limit)
    out: list[tuple[uuid.UUID, float]] = []
    for h in hits:
        oid = (h.payload or {}).get("obj_id")
        if oid:
            try:
                out.append((uuid.UUID(oid), h.score))
            except ValueError:
                continue
    return out


async def search_messages_live(
    session: AsyncSession, *, query: str, statuses: list[str], agent_key: HermesInstance,
    limit: int = 10,
) -> list[Message]:
    """Гибрид-поиск новостей с реальным вектор-ranker'ом (MCP get_pending/get_posted)."""
    async def ranker(q: str, lim: int):
        return await _vector_ids(session, q, "message", lim, agent_key)

    return await search_messages(session, query=query, statuses=statuses, limit=limit, ranker=ranker)


async def search_posts_live(
    session: AsyncSession, *, query: str, statuses: list[str], agent_key: HermesInstance,
    limit: int = 10,
) -> list[Post]:
    """Гибрид-поиск постов с реальным вектор-ranker'ом (MCP find_posts — дедуп)."""
    async def ranker(q: str, lim: int):
        return await _vector_ids(session, q, "post", lim, agent_key)

    return await search_posts(session, query=query, statuses=statuses, limit=limit, ranker=ranker)
