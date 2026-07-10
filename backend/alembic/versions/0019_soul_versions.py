"""soul_versions: история версий SOUL.md (персоны Hermes) для отката на экране «Персона».

Активный SOUL — файл на общем томе (правят владелец из веба и агент тулом edit_soul, hermes грузит
его в системный промпт). При каждой записи сюда пишется снимок (кто/когда) → владелец может откатиться.

Revision ID: 0019
Revises: 0018
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "soul_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("author", sa.String(length=16), nullable=False),  # owner | agent
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("soul_versions")
