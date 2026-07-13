"""Схема очереди Procrastinate (procrastinate_jobs/_events/_periodic_defers/_workers + типы) через
встроенный SQL библиотеки. Раньше её накатывал сам воркер (`schema --apply`) — перенесли в Alembic,
чтобы `alembic upgrade head` давал воспроизводимое состояние БД (образец — blik-server 008).

schema.sql — >20 statement'ов; asyncpg не умеет multi-command prepared, поэтому идём через raw
asyncpg-соединение (не-prepared execute поддерживает несколько команд).

Revision ID: 0022
Revises: 0021
"""
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def _schema_sql() -> str:
    from importlib import resources

    return resources.files("procrastinate.sql").joinpath("schema.sql").read_text(encoding="utf-8")


def upgrade() -> None:
    import sqlalchemy as sa
    from sqlalchemy.util import await_only

    bind = op.get_bind()
    # Идемпотентность: если старая версия воркера уже накатила схему (`procrastinate schema --apply`),
    # объекты procrastinate_* уже есть, а schema.sql создаёт их БЕЗ IF NOT EXISTS → повторное применение
    # упало бы. В этом случае пропускаем (схема уже стоит).
    if "procrastinate_jobs" in sa.inspect(bind).get_table_names():
        return

    sql_text = _schema_sql()
    asyncpg_conn = bind.connection.connection.driver_connection

    async def _apply():
        await asyncpg_conn.execute(sql_text)

    await_only(_apply())


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS procrastinate_events CASCADE;
        DROP TABLE IF EXISTS procrastinate_periodic_defers CASCADE;
        DROP TABLE IF EXISTS procrastinate_workers CASCADE;
        DROP TABLE IF EXISTS procrastinate_jobs CASCADE;
        DROP TYPE IF EXISTS procrastinate_job_status CASCADE;
        DROP TYPE IF EXISTS procrastinate_job_event_type CASCADE;
        """
    )
