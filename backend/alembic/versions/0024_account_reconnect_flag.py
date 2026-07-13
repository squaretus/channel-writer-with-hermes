"""Флаг ручного переподключения TG-аккаунта.

accounts.reconnect_requested_at — сигнал API→listener: кнопка «Переподключить» в админке
ставит время, listener считывает флаг, форсирует переподнятие сессии и обнуляет его.

Revision ID: 0024
Revises: 0023
"""
import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("reconnect_requested_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("accounts", "reconnect_requested_at")
