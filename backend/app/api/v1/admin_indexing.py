"""Админ-роутер вкладки «Индексация»: статус фонового индексатора новостей + история прогонов
(read-only). Индексацию выполняет отдельный воркер (app/tasks/indexing.py), здесь только обзор."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...database import get_session
from ...schemas.indexing import IndexingOverviewOut, IndexingRunTrigger
from ...services import index_status as svc

router = APIRouter(prefix="/admin", tags=["admin-indexing"])


@router.get("/indexing", response_model=IndexingOverviewOut)
async def indexing_overview(session: AsyncSession = Depends(get_session)):
    return await svc.indexing_overview(session)


@router.post("/indexing/run", response_model=IndexingRunTrigger)
async def indexing_run_now():
    """Ручной запуск индексатора: ставим задачу в очередь Procrastinate (тот же lock, что у periodic —
    без гонки). Если прогон уже запланирован/идёт — не дублируем."""
    from procrastinate import exceptions as pexc

    from ...tasks import task_app
    from ...tasks.indexing import index_news

    try:
        async with task_app.open_async():
            await index_news.defer_async(timestamp=0)
        return {"ok": True, "queued": True, "detail": "Индексация запущена"}
    except pexc.AlreadyEnqueued:
        return {"ok": True, "queued": False, "detail": "Прогон уже запланирован"}
