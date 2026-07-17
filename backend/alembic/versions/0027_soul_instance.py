"""Разделить историю SOUL по physical Hermes instance.

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op


revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "soul_versions",
        sa.Column("instance", sa.String(length=16), nullable=False, server_default="editorial"),
    )
    op.alter_column("soul_versions", "instance", server_default=None)
    op.create_index(
        "ix_soul_versions_instance_created", "soul_versions", ["instance", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_soul_versions_instance_created", table_name="soul_versions")
    op.drop_column("soul_versions", "instance")
