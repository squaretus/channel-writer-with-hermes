"""mail intelligence: ящики, письма, потоки, устойчивые решения, прогоны синка

Дедуп писем — как везде в проекте: UNIQUE по hash + ON CONFLICT DO NOTHING. У Gmail одно письмо
видно и в папке, и во «Всех письмах», поэтому без этого пришли бы дубли.

mail_decisions — центр всей фичи: без устойчивого решения по потоку недельный проход агента
предлагал бы одно и то же по кругу.

Revision ID: 0040
Revises: 0039
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mail_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("imap_host", sa.String(length=200), nullable=False),
        sa.Column("imap_port", sa.Integer(), server_default="993", nullable=False),
        sa.Column("provider", sa.String(length=40), server_default="other", nullable=False),
        sa.Column("secret_env", sa.String(length=128), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("sync_state", pg.JSONB(), server_default="{}", nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_mail_accounts_email"),
    )

    op.create_table(
        "mail_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("folder", sa.String(length=200), nullable=False),
        sa.Column("folder_role", sa.String(length=20), server_default="other", nullable=False),
        sa.Column("uid", sa.String(length=40), nullable=False),
        sa.Column("message_id", sa.String(length=400), nullable=False),
        sa.Column("in_reply_to", sa.String(length=400), server_default="", nullable=False),
        sa.Column("references", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("thread_key", sa.String(length=400), server_default="", nullable=False),
        sa.Column("from_addr", sa.String(length=320), server_default="", nullable=False),
        sa.Column("from_name", sa.String(length=200), server_default="", nullable=False),
        sa.Column("to_addrs", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("subject", sa.String(length=500), server_default="", nullable=False),
        sa.Column("date_sent", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snippet", sa.Text(), server_default="", nullable=False),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("has_attachments", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("attachments", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("list_id", sa.String(length=200), server_default="", nullable=False),
        sa.Column("list_unsubscribe", sa.String(length=1000), nullable=True),
        sa.Column("list_unsubscribe_mailto", sa.String(length=320), nullable=True),
        sa.Column("one_click", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("seen", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("stream_key", sa.String(length=320), server_default="", nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.Column("indexed_by", pg.JSONB(), server_default="[]", nullable=False),
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["mail_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hash", name="uq_mail_messages_hash"),
    )
    op.create_index("ix_mail_messages_account_folder", "mail_messages", ["account_id", "folder"])
    op.create_index("ix_mail_messages_stream", "mail_messages", ["account_id", "stream_key"])
    op.create_index("ix_mail_messages_thread", "mail_messages", ["thread_key"])
    op.create_index("ix_mail_messages_date", "mail_messages", ["date_sent"])
    op.create_index(
        "ix_mail_messages_needs_body",
        "mail_messages",
        ["account_id"],
        postgresql_where=sa.text("body_text IS NULL"),
    )

    op.create_table(
        "mail_streams",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("stream_key", sa.String(length=320), nullable=False),
        sa.Column("display_name", sa.String(length=200), server_default="", nullable=False),
        sa.Column("kind", sa.String(length=20), server_default="unknown", nullable=False),
        sa.Column("msg_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unread_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("spam_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unsubscribe_url", sa.String(length=1000), nullable=True),
        sa.Column("unsubscribe_mailto", sa.String(length=320), nullable=True),
        sa.Column("one_click", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["mail_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "stream_key", name="uq_mail_streams_account_key"),
    )

    op.create_table(
        "mail_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("stream_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("decided_by", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["stream_id"], ["mail_streams.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mail_decisions_stream", "mail_decisions", ["stream_id"])

    op.create_table(
        "mail_sync_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column("phase", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("added", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["mail_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mail_sync_runs_created", "mail_sync_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_mail_sync_runs_created", table_name="mail_sync_runs")
    op.drop_table("mail_sync_runs")
    op.drop_index("ix_mail_decisions_stream", table_name="mail_decisions")
    op.drop_table("mail_decisions")
    op.drop_table("mail_streams")
    for name in (
        "ix_mail_messages_needs_body",
        "ix_mail_messages_date",
        "ix_mail_messages_thread",
        "ix_mail_messages_stream",
        "ix_mail_messages_account_folder",
    ):
        op.drop_index(name, table_name="mail_messages")
    op.drop_table("mail_messages")
    op.drop_table("mail_accounts")
