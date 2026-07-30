"""Периодик синка почты.

Раз в 30 минут: чаще не нужно, потому что недельный проход агента всё равно реже, а ящик — не
лайв-лента. Ящики без `enabled` пропускаются, так что при пустом списке цикл ничего не делает."""
from __future__ import annotations

from app.services.mail_sync import run_mail_cycle

from . import task_app


@task_app.periodic(cron="*/30 * * * *")
@task_app.task(queueing_lock="sync_mail")
async def sync_mail(timestamp: int) -> None:
    await run_mail_cycle()
