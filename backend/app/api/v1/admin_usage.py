"""Админ-роутер дашборда «Использование»: свод/таймлайн/последние запросы к LLM-провайдерам.
Один эндпоинт — один round-trip. period — тот же контракт, что у ленты (пресет | JSON-range)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...database import get_session
from ...schemas.llm_usage import LlmUsageOut, UsageDetailOut
from ...services import llm_usage as usage_svc
from ...services.period import resolve_period

router = APIRouter(prefix="/admin", tags=["llm-usage"])


@router.get("/llm-usage", response_model=LlmUsageOut)
async def llm_usage(
    period: str | None = Query(None, description="пресет (1h/24h/7d) или JSON [startISO,endISO]"),
    source: list[str] | None = Query(None, description="повторяемый: proxy|test|probe (дефолт proxy)"),
    recent_limit: int = Query(50, ge=1, le=500, description="сколько последних запросов вернуть"),
    session: AsyncSession = Depends(get_session),
):
    sources = source or ["proxy"]
    bad = [s for s in sources if s not in usage_svc.SOURCES]
    if bad:
        raise HTTPException(422, detail=f"недопустимый source: {bad[0]!r} (ожидался из {usage_svc.SOURCES})")
    try:
        start, end = resolve_period(period)
    except ValueError as e:
        raise HTTPException(422, detail=str(e))
    bucket = usage_svc.pick_bucket(start, end)
    return LlmUsageOut(
        bucket=bucket,
        summary=await usage_svc.usage_summary(session, start=start, end=end, sources=sources),
        timeline=await usage_svc.usage_timeline(
            session, start=start, end=end, sources=sources, bucket=bucket
        ),
        recent=await usage_svc.recent_usage(
            session, start=start, end=end, sources=sources, limit=recent_limit
        ),
    )


@router.get("/llm-usage/{usage_id}", response_model=UsageDetailOut)
async def llm_usage_detail(usage_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """Деталка запроса (клик по строке таблицы): мета + тела запроса/ответа (непустые у ошибок)."""
    row = await usage_svc.usage_detail(session, usage_id)
    if row is None:
        raise HTTPException(404, detail="запись учёта не найдена")
    return row
