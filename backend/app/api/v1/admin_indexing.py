"""Админ-роутер вкладки «Индексация»: статус фонового индексатора новостей + история прогонов
(read-only). Индексацию выполняет отдельный воркер (app/tasks/indexing.py), здесь только обзор."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...database import get_session
from ...schemas.indexing import IndexingOverviewOut
from ...services import index_status as svc

router = APIRouter(prefix="/admin", tags=["admin-indexing"])


@router.get("/indexing", response_model=IndexingOverviewOut)
async def indexing_overview(session: AsyncSession = Depends(get_session)):
    return await svc.indexing_overview(session)
