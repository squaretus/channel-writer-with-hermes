"""Схемы экрана «Расписание»: cron-задачи Hermes (read-only) + история прогонов.
Источник — jobs.json Hermes (services/hermes_cron), не наша БД."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class CronSchedule(BaseModel):
    kind: str | None
    minutes: int | None
    expr: str | None
    display: str | None


class CronJob(BaseModel):
    id: str | None
    name: str
    prompt: str
    schedule: CronSchedule
    friendly: str
    enabled: bool
    state: str | None
    paused_at: datetime | None
    deliver: str | None
    next_run_at: datetime | None
    last_run_at: datetime | None
    last_status: str | None
    last_error: str = ""
    last_delivery_error: str = ""
    created_at: datetime | None


class CronJobsOut(BaseModel):
    jobs: list[CronJob]
    unavailable: bool = False


class CronJobRun(BaseModel):
    session_id: str
    title: str
    started_at: datetime | None


class CronJobRunsOut(BaseModel):
    runs: list[CronJobRun]
