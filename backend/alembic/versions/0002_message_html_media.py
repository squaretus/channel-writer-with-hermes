"""message html + media refs

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("html", sa.Text(), nullable=False, server_default=""))
    # media уже JSONB; новые строки хранят массив рефов (старые {} терпит валидатор схемы).


def downgrade() -> None:
    op.drop_column("messages", "html")
