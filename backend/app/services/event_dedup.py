"""Дедуп уровня СОБЫТИЯ: блокирует повтор того же инфоповода, а не смежную тему.

Заменяет теговый `posts.overlapping_recent_post`, который считал дублем пересечение хотя бы одного
тега за 24ч. Теги AI-новостей общие (`ai`, `google`, `open-source`), поэтому гейт резал любую вторую
AI-новость за сутки и пропускал только то, что не по теме канала (прод, 16.07.2026: 18 отказов
против 9 публикаций → пост про Stranger Things).

Теги здесь не решают НИЧЕГО. Слои, по убыванию надёжности: та же новость-источник → тот же
canonical URL → семантически то же событие. Нет эмбеддингов/Qdrant → `unavailable` и fail-open:
молчаливое «дублей нет» опаснее пропущенного дубля, поэтому недоступность говорится вслух.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post
from app.models.post_source import PostSource
from app.services.research_sources import canonical_url


# Сколько соседей просим у вектор-поиска: дубль ожидается в самом верху выдачи.
_VECTOR_LIMIT = 10

# Что именно совпало. Единый словарь: агент должен понимать причину, а не получать голое «дубль».
REASON_LABELS = {
    "same_source": "та же новость-источник",
    "same_url": "та же статья",
    "same_event": "то же событие",
}


def _is_recent(post: Post, hours: int) -> bool:
    posted_at = post.posted_at
    if posted_at is None:
        return False
    if posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)
    return posted_at >= datetime.now(timezone.utc) - timedelta(hours=hours)


@dataclass(frozen=True)
class DedupVerdict:
    """Объяснимый вердикт: агент должен понимать, ЧТО именно совпало, а не получать голое «дубль»."""

    duplicate: bool
    reason: str  # same_source | same_url | same_event | no_match | unavailable
    matched_post_id: str | None = None
    matched_post_url: str | None = None
    similarity: float | None = None


async def _post_by_source(session: AsyncSession, mids: Sequence[uuid.UUID]) -> Post | None:
    if not mids:
        return None
    q = (
        select(Post)
        .join(PostSource, PostSource.post_id == Post.id)
        .where(PostSource.message_id.in_(list(mids)), Post.status == "posted")
        .limit(1)
    )
    return (await session.execute(q)).scalars().first()


def _post_urls(post: Post) -> set[str]:
    return {
        canonical_url(s["url"]) for s in (post.research_sources or []) if isinstance(s, dict) and s.get("url")
    }


async def _post_by_url(session: AsyncSession, urls: Sequence[str], hours: int) -> Post | None:
    wanted = {canonical_url(u) for u in urls if u}
    if not wanted:
        return None
    from app.services.posts import recent_posted

    for post in await recent_posted(session, hours=hours, limit=50):
        if wanted & _post_urls(post):
            return post
    return None


async def check_event(
    session: AsyncSession,
    *,
    source_message_ids: Sequence[uuid.UUID] = (),
    source_urls: Sequence[str] = (),
    title: str = "",
    summary: str = "",
    hours: int = 72,
    ranker=None,
) -> DedupVerdict:
    """Вердикт по кандидату. `ranker` — граница векторного поиска: async (text, limit) → список
    (post_id, score) либо None, если семантика недоступна."""
    matched = await _post_by_source(session, source_message_ids)
    if matched is not None:
        return _duplicate(matched, "same_source")

    matched = await _post_by_url(session, source_urls, hours)
    if matched is not None:
        return _duplicate(matched, "same_url")

    return await _check_semantic(session, title=title, summary=summary, hours=hours, ranker=ranker)


def _duplicate(post: Post, reason: str, similarity: float | None = None) -> DedupVerdict:
    from app.mcp.helpers import _channel_post_url

    url = _channel_post_url(post.target, post.external_id) if post.external_id else None
    return DedupVerdict(
        True, reason, matched_post_id=str(post.id), matched_post_url=url, similarity=similarity
    )


async def _vector_hits(session, text: str, limit: int) -> list[tuple[uuid.UUID, float]] | None:
    """Граница эмбеддингов+Qdrant. None = слой недоступен (нет провайдера / не эмбеднулось / Qdrant
    лежит); [] = слой работает и похожих постов нет. Их нельзя путать — см. модульный докстринг."""
    import httpx

    from app.config import settings
    from app.services import embeddings, vector_store

    provider = await embeddings.get_embedding_provider(session)
    if provider is None:
        print("[event_dedup] нет embedding-провайдера — семантический слой дедупа недоступен")
        return None
    try:
        async with httpx.AsyncClient() as client:
            vecs = await embeddings.embed_texts(client, provider, [text])
    except Exception as e:  # noqa: BLE001 — недоступность, но не молча
        print(f"[event_dedup] эмбеддинг кандидата не удался: {e}")
        return None
    if not vecs or not vecs[0]:
        return None
    vec = vecs[0]
    name = vector_store.collection_name(provider.provider_type, provider.model, len(vec))
    try:
        hits = await vector_store.search(
            name, vec, obj_type="post", limit=limit,
            score_threshold=settings.event_dedup_similarity, strict=True,
        )
    except Exception as e:  # noqa: BLE001 — Qdrant недоступен: НЕ «дублей нет»
        print(f"[event_dedup] Qdrant недоступен, семантический слой дедупа пропущен: {e}")
        return None
    out: list[tuple[uuid.UUID, float]] = []
    for h in hits:
        oid = (h.payload or {}).get("obj_id")
        if not oid:
            continue
        try:
            out.append((uuid.UUID(oid), h.score))
        except ValueError:
            continue
    return out


def live_ranker(session):
    """Прод-ranker для check_event (по образцу news_search.*_live)."""

    async def ranker(text: str, limit: int):
        return await _vector_hits(session, text, limit)

    return ranker


async def _check_semantic(session, *, title: str, summary: str, hours: int, ranker) -> DedupVerdict:
    from app.config import settings

    probe = "\n".join(p for p in ((title or "").strip(), (summary or "").strip()) if p)
    if not probe:
        return DedupVerdict(False, "no_match")

    hits = await ranker(probe, _VECTOR_LIMIT) if ranker is not None else None
    if hits is None:
        return DedupVerdict(False, "unavailable")

    threshold = settings.event_dedup_similarity
    for post_id, score in hits:
        if score < threshold:
            continue
        post = await session.get(Post, post_id)
        if post is None or post.status != "posted" or not _is_recent(post, hours):
            continue
        return _duplicate(post, "same_event", similarity=score)
    return DedupVerdict(False, "no_match")
