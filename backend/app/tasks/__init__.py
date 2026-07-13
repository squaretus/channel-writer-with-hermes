"""Procrastinate-приложение (Postgres-очередь, аналог Celery). Воркер-контейнер:
`procrastinate --app=app.tasks.task_app worker`. Схему очереди воркер накатывает сам
(`procrastinate schema --apply`), в Alembic её нет (управляется библиотекой)."""
from __future__ import annotations

from procrastinate import App, PsycopgConnector

from app.config import settings

task_app = App(connector=PsycopgConnector(conninfo=settings.procrastinate_dsn))

# Регистрация задач при импорте приложения (иначе воркер их не увидит).
from app.tasks import indexing  # noqa: E402,F401
