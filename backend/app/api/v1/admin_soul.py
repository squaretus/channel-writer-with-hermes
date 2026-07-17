"""Админ-роутер экрана «Персона»: SOUL.md агента (просмотр/правка владельцем) + история версий/откат.

Активный SOUL — файл на общем томе (его же правит агент MCP-тулом edit_soul и грузит hermes в
системный промпт); версии — в Postgres. Путь пуст / нет файла → unavailable-заглушка (как «Расписание»/
«Чаты с агентами»). Правка применяется со следующей сессии агента (промпт заморожен на сессию)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import HermesInstance, settings
from ...database import get_session
from ...models.soul_version import SoulVersion
from ...schemas.soul import (
    SoulOut,
    SoulUpdate,
    SoulVersionDetail,
    SoulVersionItem,
    SoulVersionsOut,
)
from ...services import soul as soul_svc

router = APIRouter(prefix="/admin/soul", tags=["admin-soul"])


def _item(v: SoulVersion) -> SoulVersionItem:
    return SoulVersionItem(
        id=str(v.id), instance=v.instance, author=v.author, note=v.note,
        char_count=v.char_count, created_at=v.created_at
    )


@router.get("", response_model=SoulOut)
async def get_soul(instance: HermesInstance = Query("personal")):
    return await soul_svc.read_soul(settings.hermes_paths(instance).soul_path)


@router.put("", response_model=SoulOut)
async def update_soul(
    body: SoulUpdate,
    instance: HermesInstance = Query("personal"),
    session: AsyncSession = Depends(get_session),
):
    path = settings.hermes_paths(instance).soul_path
    try:
        await soul_svc.write_soul(
            session, path, body.content, author="owner", instance=instance
        )
    except soul_svc.SoulError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return await soul_svc.read_soul(path)


@router.get("/versions", response_model=SoulVersionsOut)
async def soul_versions(
    instance: HermesInstance = Query("personal"),
    session: AsyncSession = Depends(get_session),
):
    rows = await soul_svc.list_versions(session, instance)
    return {"versions": [_item(v) for v in rows]}


@router.get("/versions/{version_id}", response_model=SoulVersionDetail)
async def soul_version(
    version_id: uuid.UUID,
    instance: HermesInstance = Query("personal"),
    session: AsyncSession = Depends(get_session),
):
    v = await soul_svc.get_version(session, version_id, instance)
    if v is None:
        raise HTTPException(status_code=404, detail="версия не найдена")
    return SoulVersionDetail(
        id=str(v.id), instance=v.instance, author=v.author, note=v.note, char_count=v.char_count,
        created_at=v.created_at, content=v.content,
    )


@router.post("/versions/{version_id}/revert", response_model=SoulOut)
async def revert_soul(
    version_id: uuid.UUID,
    instance: HermesInstance = Query("personal"),
    session: AsyncSession = Depends(get_session),
):
    path = settings.hermes_paths(instance).soul_path
    try:
        v = await soul_svc.revert(
            session, path, version_id, instance=instance, author="owner"
        )
    except soul_svc.SoulError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if v is None:
        raise HTTPException(status_code=404, detail="версия не найдена")
    return await soul_svc.read_soul(path)
