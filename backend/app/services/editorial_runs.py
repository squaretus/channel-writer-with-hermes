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
from sqlalchemy.dialects.postgresql import insert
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


def hour_slot(value: datetime | None = None) -> datetime:
    value = value or _now()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc)
    return value.replace(minute=0, second=0, microsecond=0)


def origin_for_mcp_profile(profile: str) -> str:
    return "cron" if profile == "editorial-cron" else "manual"


_FINISH_STATUSES = {
    "no_worthy_story": "skipped",
    "editorial_skip": "skipped",
    "insufficient_evidence": "blocked",
    "duplicate_event": "blocked",
}


def finish_status(outcome: str) -> str:
    try:
        return _FINISH_STATUSES[outcome]
    except KeyError as exc:
        raise ValueError("invalid editorial finish outcome") from exc


async def open_or_resume_slot(
    session: AsyncSession,
    *,
    kind: str = "news",
    origin: str = "cron",
    at: datetime | None = None,
    candidates: list | None = None,
    feed_shape: dict | None = None,
) -> EditorialRun:
    """Идемпотентно открыть UTC-hour slot; конкурентные вызовы получают одну строку."""
    slot = hour_slot(at)
    await session.execute(
        update(EditorialRun)
        .where(
            EditorialRun.origin == origin,
            EditorialRun.status.in_(OPEN_STATES),
            EditorialRun.slot_started_at < slot,
        )
        .values(status="abandoned", outcome="abandoned", closed_at=_now())
    )
    stmt = (
        insert(EditorialRun)
        .values(
            id=uuid7(),
            kind=kind,
            origin=origin,
            slot_started_at=slot,
            status="selecting",
            candidates_shown=candidates or [],
            feed_shape=feed_shape or {},
            model_route="editorial",
        )
        .on_conflict_do_nothing(
            index_elements=["kind", "origin", "slot_started_at"]
        )
    )
    await session.execute(stmt)
    await session.commit()
    run = (
        await session.execute(
            select(EditorialRun).where(
                EditorialRun.kind == kind,
                EditorialRun.origin == origin,
                EditorialRun.slot_started_at == slot,
            )
        )
    ).scalar_one()
    return run


async def open_run(session: AsyncSession, *, kind: str = "news", candidates: list | None = None,
                   feed_shape: dict | None = None) -> EditorialRun:
    """Совместимый manual wrapper; новые callers используют open_or_resume_slot."""
    return await open_or_resume_slot(
        session, kind=kind, origin="manual", candidates=candidates, feed_shape=feed_shape
    )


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


async def finish_run(
    session: AsyncSession, run: EditorialRun, *, outcome: str, rationale: str
) -> EditorialRun:
    run.status = finish_status(outcome)
    run.outcome = outcome
    run.decision = (rationale or "").strip()[:4000]
    run.rationale = run.decision
    run.closed_at = _now()
    await session.commit()
    await session.refresh(run)
    return run


async def record_dedup(session: AsyncSession, run_id: str, verdict: str) -> None:
    try:
        rid = uuid.UUID(str(run_id))
    except (TypeError, ValueError):
        return
    run = await session.get(EditorialRun, rid)
    if run is not None:
        run.dedup_verdict = verdict
        await session.commit()


async def record_evidence(
    session: AsyncSession, run: EditorialRun, *, evidence: list[dict]
) -> None:
    """Сохранить уже проверенный evidence ledger на самом проходе для аудита решения."""
    run.research_evidence = [dict(item) for item in evidence]
    await session.commit()


async def recent_runs(
    session: AsyncSession,
    *,
    limit: int = 50,
    status: str | None = None,
    origin: str | None = None,
) -> list[EditorialRun]:
    q = select(EditorialRun)
    if status:
        q = q.where(EditorialRun.status == status)
    if origin:
        q = q.where(EditorialRun.origin == origin)
    q = q.order_by(EditorialRun.slot_started_at.desc(), EditorialRun.opened_at.desc()).limit(limit)
    return list((await session.execute(q)).scalars().all())


async def run_by_id(session: AsyncSession, run_id: uuid.UUID) -> EditorialRun | None:
    return await session.get(EditorialRun, run_id)


async def run_output(session: AsyncSession, run: EditorialRun, *, detail: bool) -> dict:
    from app.models.post import Post
    from app.mcp.helpers import _channel_post_url

    post_url = None
    if run.post_id:
        post = await session.get(Post, run.post_id)
        if post is not None and post.external_id:
            post_url = _channel_post_url(post.target, post.external_id)
    data = {
        "id": run.id,
        "kind": run.kind,
        "origin": run.origin,
        "slot_started_at": run.slot_started_at,
        "status": run.status,
        "outcome": run.outcome,
        "decision": run.decision,
        "model_route": run.model_route,
        "dedup_verdict": run.dedup_verdict,
        "publish_attempts": run.publish_attempts,
        "candidate_count": len(run.candidates_shown or []),
        "post_id": run.post_id,
        "post_url": post_url,
        "opened_at": run.opened_at,
        "closed_at": run.closed_at,
    }
    if detail:
        from app.models.editorial_image_receipt import EditorialImageReceipt

        image = (
            await session.execute(
                select(EditorialImageReceipt).where(
                    EditorialImageReceipt.editorial_run_id == run.id
                )
            )
        ).scalar_one_or_none()
        data.update(
            candidates_shown=run.candidates_shown or [],
            feed_shape=run.feed_shape or {},
            selected_message_ids=run.selected_message_ids or [],
            rationale=run.rationale or "",
            rejections=run.rejections or [],
            research_evidence=run.research_evidence or [],
            shadow_preview_text=run.shadow_preview_text or "",
            shadow_preview_sources=run.shadow_preview_sources or [],
            shadow_preview_media_path=run.shadow_preview_media_path or "",
            image_receipt=(
                {
                    "image_ref": str(image.id),
                    "status": image.status,
                    "aspect_ratio": image.aspect_ratio,
                    "provider": image.provider,
                    "model": image.model,
                    "content_hash": image.content_hash,
                    "error": image.error,
                    "created_at": image.created_at,
                    "completed_at": image.completed_at,
                }
                if image is not None else None
            ),
            error=run.error or "",
        )
    return data
