"""Наблюдаемость автономных редакционных slots."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.schemas.editorial_run import EditorialRunDetailOut, EditorialRunListOut, EditorialStatusOut
from app.services import editorial_runs as runs_svc
from app.services.editorial_control import get_control

router = APIRouter(prefix="/admin/editorial", tags=["editorial-runs"])


@router.get("/runs", response_model=list[EditorialRunListOut])
async def list_runs(
    limit: int = Query(50, ge=1, le=200),
    status: str | None = None,
    origin: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    runs = await runs_svc.recent_runs(session, limit=limit, status=status, origin=origin)
    return [await runs_svc.run_output(session, run, detail=False) for run in runs]


@router.get("/runs/{run_id}", response_model=EditorialRunDetailOut)
async def get_run(run_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    run = await runs_svc.run_by_id(session, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="редакционный slot не найден")
    return await runs_svc.run_output(session, run, detail=True)


@router.get("/status", response_model=EditorialStatusOut)
async def get_status(session: AsyncSession = Depends(get_session)):
    control = await get_control(session)
    latest = await runs_svc.recent_runs(session, limit=1)
    return {
        "enabled": control.enabled,
        "reason": control.reason,
        "current_or_latest": (
            await runs_svc.run_output(session, latest[0], detail=False) if latest else None
        ),
    }
