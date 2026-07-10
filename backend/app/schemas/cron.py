"""Схемы экрана «Расписание»: cron-задачи Hermes (read-only) + история прогонов.
Источник — jobs.json Hermes (services/hermes_cron), не наша БД."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class CronSchedule(BaseModel):
    kind: str | None  # interval | cron | once
    minutes: int | None  # для interval
    expr: str | None  # для cron
    display: str | None  # исходный display Hermes


class CronJob(BaseModel):
    id: str | None
    name: str
    prompt: str  # read-only (правка — через чат с ботом)
    schedule: CronSchedule
    friendly: str  # человекочитаемое расписание («каждые 3 ч» / «раз в сутки» / cron-выражение)
    enabled: bool
    state: str | None  # scheduled | paused | ...
    paused_at: datetime | None
    deliver: str | None  # telegram | local | ...
    next_run_at: datetime | None
    last_run_at: datetime | None
    last_status: str | None  # success | error | None (ещё не запускалась)
    last_error: str = ""
    last_delivery_error: str = ""
    created_at: datetime | None


class CronJobsOut(BaseModel):
    jobs: list[CronJob]
    unavailable: bool = False  # файла нет / схема jobs.json уехала — фронт показывает заглушку


class CronJobRun(BaseModel):
    session_id: str  # линк в «Админ-чат»: /chat/{session_id}
    title: str
    started_at: datetime | None


class CronJobRunsOut(BaseModel):
    runs: list[CronJobRun]
