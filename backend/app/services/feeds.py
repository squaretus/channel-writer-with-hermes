"""CRUD RSS-источников + сид дефолтных лент (Hacker News и т.п.)."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.feed import Feed
from ..schemas.feed import FeedCreate, FeedUpdate

# Пресеты лент — заводятся при первом старте (включены). Hacker News заведён как RSS.
_SEED = [
    ("https://hnrss.org/frontpage", "Hacker News"),
    ("https://feeds.arstechnica.com/arstechnica/technology-lab", "Ars Technica"),
]


async def list_feeds(session: AsyncSession, q: str | None = None) -> list[Feed]:
    """Список лент; q — серверный поиск по url И названию (ilike %…% с экранированием %/_)."""
    query = select(Feed).order_by(Feed.created_at)
    if q and q.strip():
        s = q.strip()
        query = query.where(
            Feed.url.icontains(s, autoescape=True) | Feed.title.icontains(s, autoescape=True)
        )
    rows = await session.execute(query)
    return list(rows.scalars())


async def enabled_feeds(session: AsyncSession) -> list[Feed]:
    rows = await session.execute(select(Feed).where(Feed.enabled.is_(True)))
    return list(rows.scalars())


async def create_feed(session: AsyncSession, body: FeedCreate) -> Feed:
    f = Feed(url=body.url, title=body.title, enabled=body.enabled)  # strip/формат — в схеме
    session.add(f)
    await session.commit()
    await session.refresh(f)
    return f


async def update_feed(session: AsyncSession, feed_id: uuid.UUID, body: FeedUpdate) -> Feed | None:
    f = await session.get(Feed, feed_id)
    if f is None:
        return None
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(f, field, value)
    await session.commit()
    await session.refresh(f)
    return f


async def delete_feed(session: AsyncSession, feed_id: uuid.UUID) -> bool:
    f = await session.get(Feed, feed_id)
    if f is None:
        return False
    await session.delete(f)
    await session.commit()
    return True


async def seed_default_feeds(session: AsyncSession) -> None:
    """Идемпотентно: если лент нет — завести пресеты (Hacker News и т.п.)."""
    if (await session.execute(select(Feed.id).limit(1))).first() is not None:
        return
    for url, title in _SEED:
        session.add(Feed(url=url, title=title, enabled=True))
    await session.commit()
