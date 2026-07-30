"""Гибрид-поиск по письмам: ilike (Postgres) ∪ вектор (Qdrant/RAG).

Тот же контракт, что у ``news_search``: вектор недоступен (нет embedding-провайдера / Qdrant /
ошибка) → остаётся только ilike, без падений. ``search_mail`` — чистая оркестрация с инъекцией
ranker'а, ``search_mail_live`` — прод с реальным ранкером."""
from __future__ import annotations

import uuid
from typing import Awaitable, Callable

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import HermesInstance

from ..models.mail_message import MailMessage
from . import embeddings, vector_store
from . import mail_messages as mail_svc

Ranker = Callable[[str, int], Awaitable[list[tuple[uuid.UUID, float]]]]

OBJ_TYPE = "mail"


def _merge(vector_objs: list, ilike_objs: list, limit: int) -> list:
    """Вектор-попадания первыми, затем ilike-only; дедуп по id."""
    ordered: list = []
    seen: set[uuid.UUID] = set()
    for obj in list(vector_objs) + list(ilike_objs):
        if obj.id not in seen:
            ordered.append(obj)
            seen.add(obj.id)
    return ordered[:limit]


async def search_mail(
    session: AsyncSession,
    *,
    query: str,
    limit: int = 10,
    account_id=None,
    ranker: Ranker | None = None,
) -> list[MailMessage]:
    q = (query or "").strip()
    if not q:
        return []

    vector_objs: list[MailMessage] = []
    if ranker is not None:
        try:
            pairs = await ranker(q, limit)
        except Exception as e:  # noqa: BLE001 — деградация до ilike, но не молча
            print(f"[mail_search] вектор-поиск недоступен, фолбэк на ilike: {e}")
            pairs = []
        if pairs:
            found = await mail_svc.mail_by_ids(session, [i for i, _ in pairs])
            vector_objs = [found[i] for i, _ in pairs if i in found]

    ilike = await mail_svc.search_by_text(session, query=q, limit=limit, account_id=account_id)
    return _merge(vector_objs, ilike, limit)


async def _vector_ids(
    session: AsyncSession, query: str, limit: int, agent_key: HermesInstance
) -> list[tuple[uuid.UUID, float]]:
    """Эмбед запроса стабильным основным провайдером агента → поиск точек mail в его коллекции."""
    provider = await embeddings.get_embedding_provider(session, agent_key)
    if provider is None:
        return []
    try:
        async with httpx.AsyncClient() as client:
            vecs = await embeddings.embed_texts(client, provider, [query])
    except Exception as e:  # noqa: BLE001
        print(f"[mail_search] эмбеддинг запроса не удался, фолбэк на ilike: {e}")
        return []
    if not vecs or not vecs[0]:
        return []
    vec = vecs[0]
    name = vector_store.collection_name(provider.provider_type, provider.model, len(vec))
    hits = await vector_store.search(name, vec, obj_type=OBJ_TYPE, limit=limit)

    out: list[tuple[uuid.UUID, float]] = []
    for hit in hits:
        oid = (hit.payload or {}).get("obj_id")
        if not oid:
            continue
        try:
            out.append((uuid.UUID(oid), hit.score))
        except ValueError:
            continue
    return out


async def search_mail_live(
    session: AsyncSession,
    *,
    query: str,
    agent_key: HermesInstance = "personal",
    limit: int = 10,
    account_id=None,
) -> list[MailMessage]:
    async def ranker(q: str, lim: int):
        return await _vector_ids(session, q, lim, agent_key)

    return await search_mail(
        session, query=query, limit=limit, account_id=account_id, ranker=ranker
    )
