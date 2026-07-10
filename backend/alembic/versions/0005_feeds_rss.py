"""feeds table + messages.source_type/nullable account_id (RSS-источники)

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # messages: RSS-новости не привязаны к TG-аккаунту.
    op.add_column("messages", sa.Column("source_type", sa.String(10), nullable=False, server_default="tg"))
    op.create_index("ix_messages_source_type", "messages", ["source_type"])
    op.alter_column("messages", "account_id", existing_type=UUID(as_uuid=True), nullable=True)

    op.create_table(
        "feeds",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("url", sa.String(500), nullable=False, unique=True),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("feeds")
    op.alter_column("messages", "account_id", existing_type=UUID(as_uuid=True), nullable=False)
    op.drop_index("ix_messages_source_type", table_name="messages")
    op.drop_column("messages", "source_type")
