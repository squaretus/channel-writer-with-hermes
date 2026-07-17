"""Дедуп уровня события с трёхсостоянийным verdict.

Exact source/URL всегда надёжны. Semantic слой сочетает локальный PostgreSQL pg_trgm и optional
embedding/Qdrant rerank. Autonomous publish разрешается только при `clear`; неоднозначность или
одновременная недоступность слоёв даёт `unknown`, а не ложное «дублей нет».
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import HermesInstance
from app.models.post import Post
from app.models.post_source import PostSource
from app.services.research_sources import canonical_url

_VECTOR_LIMIT = 10
_PG_DUPLICATE_THRESHOLD = 0.72
_PG_GRAY_THRESHOLD = 0.42
_VECTOR_DUPLICATE_THRESHOLD = 0.86
_VECTOR_REVIEW_THRESHOLD = 0.62
_TOPIC_DUPLICATE_THRESHOLD = 3
_TOPIC_STOPWORDS = frozenset(
    {
        "ai",
        "ai-model",
        "artificial-intelligence",
        "company",
        "companies",
        "google",
        "model",
        "models",
        "news",
        "open-source",
        "open-source-ai",
        "release",
        "startup",
        "startups",
        "tech",
        "technology",
    }
)

REASON_LABELS = {
    "same_source": "та же новость-источник",
    "same_url": "та же статья",
    "same_event_topics": "то же событие (совпадение сущностей/топиков)",
    "same_event_pg": "то же событие (PostgreSQL)",
    "same_event_vector": "то же событие (vector rerank)",
    "same_event_vector_gray": "возможный дубль (vector rerank)",
    "semantic_unavailable": "семантический дедуп недоступен или неоднозначен",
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
    status: str  # duplicate | clear | unknown
    reason: str
    matched_post_id: str | None = None
    matched_post_url: str | None = None
    similarity: float | None = None

    @property
    def duplicate(self) -> bool:
        return self.status == "duplicate"

    @property
    def unknown(self) -> bool:
        return self.status == "unknown"


async def _post_by_source(session: AsyncSession, mids: Sequence[uuid.UUID]) -> Post | None:
    if not mids:
        return None
    query = (
        select(Post)
        .join(PostSource, PostSource.post_id == Post.id)
        .where(PostSource.message_id.in_(list(mids)), Post.status == "posted")
        .limit(1)
    )
    return (await session.execute(query)).scalars().first()


def _post_urls(post: Post) -> set[str]:
    return {
        canonical_url(source["url"])
        for source in (post.research_sources or [])
        if isinstance(source, dict) and source.get("url")
    }


async def _post_by_url(session: AsyncSession, urls: Sequence[str], hours: int) -> Post | None:
    wanted = {canonical_url(url) for url in urls if url}
    if not wanted:
        return None
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = await session.execute(
        select(Post)
        .where(Post.status == "posted", Post.posted_at >= cutoff)
        .order_by(Post.posted_at.desc())
    )
    for post in rows.scalars():
        if wanted & _post_urls(post):
            return post
    return None


def _topic_terms(topics: Sequence[str] | None) -> set[str]:
    """High-signal event terms only: exact normalized tags plus adjacent entity shingles."""
    terms: set[str] = set()
    for raw in topics or ():
        if not isinstance(raw, str):
            continue
        norm = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
        if not norm or norm in _TOPIC_STOPWORDS:
            continue
        parts = [
            part for part in norm.split("-") if part and part not in _TOPIC_STOPWORDS
        ]
        if len(norm) >= 3:
            terms.add(norm)
        for left, right in zip(parts, parts[1:]):
            shingle = f"{left}-{right}"
            if shingle not in _TOPIC_STOPWORDS:
                terms.add(shingle)
    return terms


def _topic_overlap(
    left: Sequence[str] | None, right: Sequence[str] | None
) -> tuple[int, list[str]]:
    shared = sorted(_topic_terms(left) & _topic_terms(right))
    return len(shared), shared


async def _post_by_topic_overlap(
    session: AsyncSession, topics: Sequence[str], hours: int
) -> tuple[Post, int] | None:
    probe_terms = _topic_terms(topics)
    if len(probe_terms) < _TOPIC_DUPLICATE_THRESHOLD:
        return None
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = await session.execute(
        select(Post)
        .where(Post.status == "posted", Post.posted_at >= cutoff)
        .order_by(Post.posted_at.desc())
    )
    best: tuple[Post, int] | None = None
    for post in rows.scalars():
        score, _shared = _topic_overlap(topics, post.topics or [])
        if score < _TOPIC_DUPLICATE_THRESHOLD:
            continue
        if best is None or score > best[1]:
            best = (post, score)
    return best


def _duplicate(post: Post, reason: str, similarity: float | None = None) -> DedupVerdict:
    from app.mcp.helpers import _channel_post_url

    url = _channel_post_url(post.target, post.external_id) if post.external_id else None
    return DedupVerdict(
        "duplicate",
        reason,
        matched_post_id=str(post.id),
        matched_post_url=url,
        similarity=similarity,
    )


def semantic_verdict(
    *, pg_score: float | None, vector_hits: list[tuple[object, float]] | None
) -> tuple[str, str, float | None]:
    """Чистая политика объединения pg_trgm и vector слоя."""
    if pg_score is not None and pg_score >= _PG_DUPLICATE_THRESHOLD:
        return "duplicate", "same_event_pg", pg_score
    if vector_hits is not None:
        best = max((float(score) for _, score in vector_hits), default=0.0)
        if best >= _VECTOR_DUPLICATE_THRESHOLD:
            return "duplicate", "same_event_vector", best
        if best >= _VECTOR_REVIEW_THRESHOLD:
            return "unknown", "same_event_vector_gray", best
        return "clear", "no_match", max(pg_score or 0.0, best) or None
    if pg_score is None or pg_score >= _PG_GRAY_THRESHOLD:
        return "unknown", "semantic_unavailable", pg_score
    return "clear", "no_match", pg_score


async def _pg_hits(
    session: AsyncSession, probe: str, hours: int, limit: int = _VECTOR_LIMIT
) -> list[tuple[uuid.UUID, float]] | None:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    candidate_text = func.concat_ws(
        " ", func.coalesce(Post.title, ""), func.coalesce(Post.summary, "")
    )
    score = func.similarity(candidate_text, probe).label("score")
    try:
        rows = await session.execute(
            select(Post.id, score)
            .where(Post.status == "posted", Post.posted_at >= cutoff)
            .order_by(score.desc())
            .limit(limit)
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[event_dedup] PostgreSQL semantic layer недоступен: {exc}")
        # PostgreSQL errors abort the current transaction. Without rollback the optional vector
        # fallback and every later evidence query fail with PendingRollbackError instead of
        # returning the intended fail-closed `unknown` verdict.
        await session.rollback()
        return None
    return [(post_id, float(value or 0.0)) for post_id, value in rows]


async def _vector_hits(
    session: AsyncSession, text: str, limit: int, agent_key: HermesInstance
) -> list[tuple[uuid.UUID, float]] | None:
    import httpx

    from app.services import embeddings, vector_store

    provider = await embeddings.get_embedding_provider(session, agent_key)
    if provider is None:
        print("[event_dedup] нет embedding-провайдера — vector layer недоступен")
        return None
    try:
        async with httpx.AsyncClient() as client:
            vectors = await embeddings.embed_texts(client, provider, [text])
    except Exception as exc:  # noqa: BLE001
        print(f"[event_dedup] эмбеддинг кандидата не удался: {exc}")
        return None
    if not vectors or not vectors[0]:
        return None
    vector = vectors[0]
    name = vector_store.collection_name(provider.provider_type, provider.model, len(vector))
    try:
        hits = await vector_store.search(
            name,
            vector,
            obj_type="post",
            limit=limit,
            score_threshold=_VECTOR_REVIEW_THRESHOLD,
            strict=True,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[event_dedup] Qdrant недоступен: {exc}")
        return None
    out: list[tuple[uuid.UUID, float]] = []
    for hit in hits:
        obj_id = (hit.payload or {}).get("obj_id")
        if not obj_id:
            continue
        try:
            out.append((uuid.UUID(obj_id), hit.score))
        except ValueError:
            continue
    return out


def live_ranker(session: AsyncSession, agent_key: HermesInstance):
    async def ranker(text: str, limit: int):
        return await _vector_hits(session, text, limit, agent_key)

    return ranker


async def _check_semantic(
    session: AsyncSession, *, title: str, summary: str, hours: int, ranker
) -> DedupVerdict:
    probe = "\n".join(part for part in ((title or "").strip(), (summary or "").strip()) if part)
    if not probe:
        return DedupVerdict("unknown", "semantic_unavailable")

    pg_hits = await _pg_hits(session, probe, hours)
    pg_score = pg_hits[0][1] if pg_hits else (0.0 if pg_hits == [] else None)
    vector_hits = await ranker(probe, _VECTOR_LIMIT) if ranker is not None else None
    status, reason, similarity = semantic_verdict(
        pg_score=pg_score, vector_hits=vector_hits
    )
    if status != "duplicate":
        return DedupVerdict(status, reason, similarity=similarity)

    source_hits = pg_hits if reason == "same_event_pg" else vector_hits
    for post_id, score in source_hits or []:
        post = await session.get(Post, post_id)
        if post is not None and post.status == "posted" and _is_recent(post, hours):
            return _duplicate(post, reason, similarity=score)
    return DedupVerdict("unknown", "semantic_unavailable", similarity=similarity)


async def check_event(
    session: AsyncSession,
    *,
    source_message_ids: Sequence[uuid.UUID] = (),
    source_urls: Sequence[str] = (),
    topics: Sequence[str] = (),
    title: str = "",
    summary: str = "",
    hours: int = 72,
    ranker=None,
) -> DedupVerdict:
    matched = await _post_by_source(session, source_message_ids)
    if matched is not None:
        return _duplicate(matched, "same_source")
    matched = await _post_by_url(session, source_urls, hours)
    if matched is not None:
        return _duplicate(matched, "same_url")
    topic_match = await _post_by_topic_overlap(session, topics, hours)
    if topic_match is not None:
        matched, score = topic_match
        return _duplicate(matched, "same_event_topics", similarity=float(score))
    return await _check_semantic(
        session, title=title, summary=summary, hours=hours, ranker=ranker
    )
