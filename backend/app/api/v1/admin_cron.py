"""Админ-роутер экрана «Расписание»: cron-задачи агента (read-only) + история прогонов.
Читает jobs.json Hermes напрямую (общий том) — БЕЗ нашей БД; мутациями владеет нативный
cronjob-тул Hermes (агент правит расписание из чата). sqlite/JSON синхронные → asyncio.to_thread."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query

from ...config import settings
from ...schemas.cron import CronJobRunsOut, CronJobsOut
from ...services import hermes_cron as svc

router = APIRouter(prefix="/admin/cron", tags=["admin-cron"])


@router.get("/jobs", response_model=CronJobsOut)
async def cron_jobs():
    return await asyncio.to_thread(svc.list_jobs, settings.hermes_cron_dir)


@router.get("/jobs/{name}/runs", response_model=CronJobRunsOut)
async def cron_job_runs(name: str, limit: int = Query(20, ge=1, le=100)):
    exists = await asyncio.to_thread(svc.job_exists, settings.hermes_cron_dir, name)
    if not exists:
        raise HTTPException(404, detail="задача не найдена")
    runs = await asyncio.to_thread(svc.job_runs, settings.hermes_state_db, name, limit)
    return {"runs": runs}
