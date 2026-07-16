"""Состояние редакционного прохода на СЕРВЕРЕ, а не в голове модели.

«Один пост за проход» раньше держалось фразой в скилле («вызови тул один раз»). Слабая модель это
нарушает. Теперь: `editorial_feed` открывает run, `publish_researched_post` требует его id,
успешная публикация закрывает run — второй пост в том же проходе технически невозможен.

Отказ run НЕ закрывает: агент вправе взять другого кандидата (16.07.2026 он перебрал четырёх за
проход — это нормальная редакторская работа). Ограничивает только `MAX_PUBLISH_ATTEMPTS` — рельса
против разгона, не редакционное решение.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7

from app.models.editorial_run import OPEN_STATES, EditorialRun

# Сколько попыток публикации допускаем в одном проходе. Каждая — это research + текст; больше пяти
# означает, что агент застрял, а не выбирает.
MAX_PUBLISH_ATTEMPTS = 5
# Проход, забытый открытым (упал контейнер, модель молча вышла), не должен блокировать следующий.
_STALE_AFTER = timedelta(hours=2)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def open_run(session: AsyncSession, *, kind: str = "news", candidates: list | None = None,
                   feed_shape: dict | None = None) -> EditorialRun:
    """Открыть проход, закрыв прошлый висяк того же типа (вместо отдельного reaper'а)."""
    await session.execute(
        update(EditorialRun)
        .where(
            EditorialRun.kind == kind,
            EditorialRun.status.in_(OPEN_STATES),
            EditorialRun.opened_at < _now() - _STALE_AFTER,
        )
        .values(status="closed", outcome="abandoned", closed_at=_now())
    )
    run = EditorialRun(
        id=uuid7(), kind=kind, status="selecting",
        candidates_shown=candidates or [], feed_shape=feed_shape or {},
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return run


async def get_open_run(session: AsyncSession, run_id: str | uuid.UUID) -> EditorialRun | None:
    try:
        rid = run_id if isinstance(run_id, uuid.UUID) else uuid.UUID(str(run_id))
    except (ValueError, TypeError):
        return None
    run = await session.get(EditorialRun, rid)
    if run is None or run.status not in OPEN_STATES:
        return None
    return run


async def record_attempt(session: AsyncSession, run: EditorialRun, *, message_ids: list,
                         rationale: str = "") -> None:
    """Отметить попытку публикации: агент выбрал тему и дошёл до отправки."""
    run.status = "publish_attempted"
    run.publish_attempts = (run.publish_attempts or 0) + 1
    run.selected_message_ids = [str(m) for m in (message_ids or [])]
    if rationale:
        run.rationale = rationale
    await session.commit()


async def record_rejection(session: AsyncSession, run: EditorialRun, *, outcome: str,
                           detail: str = "") -> None:
    """Отказ по кандидату. Run остаётся ОТКРЫТЫМ — агент может взять следующего."""
    run.rejections = list(run.rejections or []) + [{"outcome": outcome, "detail": detail}]
    if (run.publish_attempts or 0) >= MAX_PUBLISH_ATTEMPTS:
        run.status = "closed"
        run.outcome = "attempts_exhausted"
        run.closed_at = _now()
    await session.commit()


async def close_published(session: AsyncSession, run: EditorialRun, *, post_id) -> None:
    """Пост вышел → проход закрыт. Это и есть рельса «один пост за проход»."""
    run.status = "published"
    run.outcome = "published"
    run.post_id = post_id
    run.closed_at = _now()
    await session.commit()


async def recent_runs(session: AsyncSession, *, limit: int = 50) -> list[EditorialRun]:
    q = select(EditorialRun).order_by(EditorialRun.opened_at.desc()).limit(limit)
    return list((await session.execute(q)).scalars().all())
