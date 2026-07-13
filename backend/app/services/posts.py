"""Операции с постами (результаты постинга Hermes) + черновики на одобрение + источники (post_sources)."""
from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Text, and_, cast, func, not_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from ..models.message import Message
from ..models.post import Post
from ..models.post_source import PostSource


def _norm_topics(topics: "Sequence[str] | None") -> list[str]:
    """Теги в lower-case + strip + дедуп с сохранением порядка (иначе матчинг recent/find промахивается)."""
    out: list[str] = []
    seen: set[str] = set()
    for t in topics or []:
        s = str(t).strip().lower()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _summary_from_text(text: str, cap: int = 200) -> str:
    """Фолбэк-саммари из текста поста (без LLM): первые ~cap символов по границе слова."""
    body = " ".join((text or "").split())
    if len(body) <= cap:
        return body
    return body[:cap].rsplit(" ", 1)[0].rstrip() + "…"


async def latest_draft(session: AsyncSession) -> Post | None:
    """Свежий черновик на одобрении (status='draft'), самый новый первым (UUIDv7 монотонен)."""
    return (
        await session.execute(
            select(Post).where(Post.status == "draft").order_by(Post.id.desc()).limit(1)
        )
    ).scalar_one_or_none()


async def post_by_external_id(session: AsyncSession, external_id: str) -> Post | None:
    """Пост по external_id (id сообщения в канале) — для удаления/статуса. Самый новый первым."""
    return (
        await session.execute(
            select(Post).where(Post.external_id == str(external_id)).order_by(Post.id.desc()).limit(1)
        )
    ).scalar_one_or_none()


async def post_by_any_message_id(session: AsyncSession, message_id: str) -> Post | None:
    """Пост по ЛЮБОМУ его сообщению в канале — текстовому (external_id) или картиночному (photo_external_id).
    Нужно, чтобы edit_post нашёл пост, какую бы из его двух ссылок ни дал владелец. Самый новый первым."""
    mid = str(message_id)
    return (
        await session.execute(
            select(Post)
            .where((Post.external_id == mid) | (Post.photo_external_id == mid))
            .order_by(Post.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def list_posts(
    session: AsyncSession, *, status: str | None = None, limit: int = 200
) -> list[Post]:
    """Посты для витрины «Публикации»: черновики / опубликованные, самые новые первыми.
    status=None → все; иначе фильтр по статусу (draft | posted | …)."""
    q = select(Post)
    if status:
        q = q.where(Post.status == status)
    q = q.order_by(Post.id.desc()).limit(limit)
    return list((await session.execute(q)).scalars())


def draft_media_path(post: Post) -> str | None:
    """Путь картинки, сохранённый в черновике (media=[{'path': ...}])."""
    for item in post.media or []:
        if isinstance(item, dict) and item.get("path"):
            return item["path"]
    return None


async def create_post(
    session: AsyncSession,
    *,
    text: str,
    target: str,
    lang: str = "ru",
    media: list | None = None,
    external_id: str | None = None,
    photo_external_id: str | None = None,
    status: str = "posted",
    message_ids: Sequence[uuid.UUID] | None = None,
    summary: str | None = None,
    topics: Sequence[str] | None = None,
) -> Post:
    """Создаёт пост + привязки к новостям-источникам (post_sources). Порядок message_ids сохраняется
    (id PostSource — uuid7, монотонен), дубли отбрасываются.

    summary/topics — память агента (дедуп + нарратив): summary авто-заполняется из текста, если пуст;
    topics нормализуются в lower-case."""
    sm = (summary or "").strip() or _summary_from_text(text)
    # Заголовок для дедуп-индекса: берём у главного источника-новости; нет источника → саммари.
    mids = list(message_ids or [])
    title: str | None = None
    if mids:
        src = await session.get(Message, mids[0])
        title = (src.title if src else None) or None
    title = title or (sm or None)
    post = Post(
        id=uuid7(), text=text, target=target, lang=lang, media=media or [],
        external_id=external_id, photo_external_id=photo_external_id, status=status,
        summary=sm or None, topics=_norm_topics(topics), title=title,
    )
    session.add(post)
    seen: set[uuid.UUID] = set()
    for mid in mids:
        if mid in seen:
            continue
        seen.add(mid)
        session.add(PostSource(id=uuid7(), post_id=post.id, message_id=mid))
    await session.commit()
    await session.refresh(post)
    return post


async def post_source_ids(session: AsyncSession, post_id: uuid.UUID) -> list[uuid.UUID]:
    """id новостей-источников поста в порядке привязки (первый — главный)."""
    q = select(PostSource.message_id).where(PostSource.post_id == post_id).order_by(PostSource.id.asc())
    return list((await session.execute(q)).scalars().all())


async def post_sources_map(
    session: AsyncSession, post_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, set[uuid.UUID]]:
    """Батч: post_id → множество id источников. Один SELECT вместо N вызовов post_source_ids
    (дедуп черновиков сравнивает наборы источников — порядок здесь не важен)."""
    if not post_ids:
        return {}
    q = select(PostSource.post_id, PostSource.message_id).where(PostSource.post_id.in_(post_ids))
    out: dict[uuid.UUID, set[uuid.UUID]] = {}
    for pid, mid in (await session.execute(q)).all():
        out.setdefault(pid, set()).add(mid)
    return out


# Индексация заголовков постов (дедуп): черновики + опубликованные с заголовком, у которых нет индекса
# под текущий ключ коллекции. key=None → ещё-не-индексированные (пустой набор).
def _posts_needs_index_clause(key: str | None):
    if key is None:
        cond = func.coalesce(func.jsonb_array_length(Post.indexed_by), 0) == 0
    else:
        cond = not_(Post.indexed_by.contains([key]))
    return and_(Post.status.in_(("draft", "posted")), Post.title.isnot(None), cond)


async def list_posts_to_index(session: AsyncSession, key: str | None = None, limit: int = 50) -> list[Post]:
    q = select(Post).where(_posts_needs_index_clause(key)).order_by(Post.created_at.desc()).limit(limit)
    return list((await session.execute(q)).scalars().all())


async def count_posts_to_index(session: AsyncSession, key: str | None = None) -> int:
    q = select(func.count()).select_from(Post).where(_posts_needs_index_clause(key))
    return int((await session.execute(q)).scalar_one())


async def posts_by_ids(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, Post]:
    """Добрать посты по id (для вектор-ветки дедуп-поиска)."""
    if not ids:
        return {}
    rows = (await session.execute(select(Post).where(Post.id.in_(ids)))).scalars()
    return {p.id: p for p in rows}


async def backfill_titles(session: AsyncSession) -> int:
    """Проставить title постам, у которых он пуст (созданы до title-only фичи): заголовок ГЛАВНОГО
    источника-новости, иначе summary, иначе обрезка текста — чтобы вся история попала в дедуп. После
    этого их подхватит индексатор (indexed_by у них пуст). Возвращает число обновлённых. Идемпотентно."""
    first_src_title = (
        select(Message.title)
        .join(PostSource, PostSource.message_id == Message.id)
        .where(PostSource.post_id == Post.id)
        .order_by(PostSource.id.asc())
        .limit(1)
        .scalar_subquery()
    )
    new_title = func.coalesce(first_src_title, Post.summary, func.left(Post.text, 300))
    stmt = (
        update(Post)
        .where(Post.title.is_(None), Post.status.in_(("draft", "posted")), new_title.isnot(None))
        .values(title=new_title)
        .execution_options(synchronize_session=False)
    )
    res = await session.execute(stmt)
    await session.commit()
    return res.rowcount or 0


def _norm_body(text: str) -> str:
    """Нормализация текста поста для сравнения дублей: схлопнуть все пробелы/переводы строк."""
    return " ".join((text or "").split())


async def recent_drafts(
    session: AsyncSession, *, minutes: int = 30, limit: int = 25
) -> list[Post]:
    """Черновики (status='draft') за последние N минут, свежие первыми — для дедупа save_draft."""
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    q = (
        select(Post)
        .where(Post.status == "draft", Post.created_at >= cutoff)
        .order_by(Post.id.desc())
        .limit(limit)
    )
    return list((await session.execute(q)).scalars().all())


async def find_recent_duplicate_draft(
    session: AsyncSession,
    *,
    text: str,
    message_ids: Sequence[uuid.UUID] | None,
    minutes: int = 30,
) -> Post | None:
    """Свежий черновик-дубль в окне minutes: тот же НАБОР источников (set-equal) ИЛИ тот же
    нормализованный текст. Идемпотентность save_draft: слабая модель в одном прогоне зовёт тул
    дважды подряд (~10-40с) → без этого получалось два одинаковых черновика + два превью владельцу
    (баг 11.07.2026 «как будто два процесса Гермеса»)."""
    want_mids = set(message_ids or [])
    want_text = _norm_body(text)
    drafts = await recent_drafts(session, minutes=minutes)
    smap = await post_sources_map(session, [d.id for d in drafts]) if want_mids else {}
    for d in drafts:
        if want_text and _norm_body(d.text) == want_text:
            return d
        if want_mids and smap.get(d.id, set()) == want_mids:
            return d
    return None


async def sources_map(
    session: AsyncSession, post_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[Message]]:
    """Батч для витрины «Публикации»: post_id → новости-источники (в порядке привязки)."""
    if not post_ids:
        return {}
    q = (
        select(PostSource.post_id, Message)
        .join(Message, Message.id == PostSource.message_id)
        .where(PostSource.post_id.in_(post_ids))
        .order_by(PostSource.id.asc())
    )
    out: dict[uuid.UUID, list[Message]] = {}
    for pid, msg in (await session.execute(q)).all():
        out.setdefault(pid, []).append(msg)
    return out


async def posts_by_message_ids(
    session: AsyncSession, message_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Post]:
    """Для MCP get_posted: message_id → его пост (при нескольких — самый новый, Post.id desc)."""
    if not message_ids:
        return {}
    q = (
        select(PostSource.message_id, Post)
        .join(Post, Post.id == PostSource.post_id)
        .where(PostSource.message_id.in_(message_ids))
        .order_by(Post.id.asc())
    )
    out: dict[uuid.UUID, Post] = {}
    for mid, post in (await session.execute(q)).all():
        out[mid] = post  # asc-порядок → последним останется самый новый
    return out


async def recent_posted(
    session: AsyncSession, *, hours: int = 24, limit: int = 20
) -> list[Post]:
    """Опубликованные посты за последние N часов, свежие первыми — память агента «что уже покрыл»
    (для MCP recent_posts). Быстрая проверка перед черновиком, без перечитывания полных постов."""
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    q = (
        select(Post)
        .where(Post.status == "posted", Post.posted_at >= cutoff)
        .order_by(Post.posted_at.desc())
        .limit(limit)
    )
    return list((await session.execute(q)).scalars().all())


async def find_posted(
    session: AsyncSession, *, query: str, limit: int = 10
) -> list[Post]:
    """Поиск опубликованных постов по summary/text/topics (ilike) — связывание событий в нарратив
    (для MCP find_posts). Пустой query отсекает вызывающий."""
    like = f"%{query.strip()}%"
    q = (
        select(Post)
        .where(
            Post.status == "posted",
            or_(
                Post.summary.ilike(like),
                Post.text.ilike(like),
                cast(Post.topics, Text).ilike(like),
            ),
        )
        .order_by(Post.posted_at.desc())
        .limit(limit)
    )
    return list((await session.execute(q)).scalars().all())


async def search_by_text(
    session: AsyncSession, *, query: str, statuses: list[str], limit: int = 10
) -> list[Post]:
    """ilike-поиск постов по title/summary/text/topics с фильтром статуса (дедуп: черновики+опубликованные).
    Часть гибрида search_posts (вектор ∪ ilike) и ilike-фолбэк. Пустой query → []."""
    q = (query or "").strip()
    if not q:
        return []
    like = f"%{q}%"
    stmt = (
        select(Post)
        .where(
            Post.status.in_(statuses),
            or_(
                Post.title.ilike(like),
                Post.summary.ilike(like),
                Post.text.ilike(like),
                cast(Post.topics, Text).ilike(like),
            ),
        )
        .order_by(Post.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def overlapping_recent_post(
    session: AsyncSession, *, topics: Sequence[str] | None, hours: int = 24
) -> Post | None:
    """Первый недавний пост (за N ч), чьи topics пересекаются с данными — мягкий дедуп-нудж для
    save_draft/publish. Пустые topics → None (сравнивать нечего)."""
    tags = set(_norm_topics(topics))
    if not tags:
        return None
    for p in await recent_posted(session, hours=hours, limit=50):
        if tags & set(_norm_topics(p.topics)):
            return p
    return None
