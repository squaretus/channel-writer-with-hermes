"""Independent general/editorial LLM provider routes.

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op
from uuid6 import uuid7

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_provider_routes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("route", sa.String(length=20), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("certified_eval_revision", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("certified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["provider_id"], ["llm_providers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "route", name="uq_llm_provider_route"),
    )
    op.create_index("ix_llm_provider_routes_provider_id", "llm_provider_routes", ["provider_id"])
    op.create_index(
        "ix_llm_provider_routes_route_position", "llm_provider_routes", ["route", "position"]
    )

    connection = op.get_bind()
    providers = connection.execute(
        sa.text(
            "SELECT id, position FROM llm_providers "
            "WHERE COALESCE(category, 'chat') = 'chat' ORDER BY position, created_at"
        )
    )
    for provider_id, position in providers:
        connection.execute(
            sa.text(
                "INSERT INTO llm_provider_routes "
                "(id, provider_id, route, position, certified_eval_revision) "
                "VALUES (:id, :provider_id, 'general', :position, '')"
            ),
            {"id": uuid7(), "provider_id": provider_id, "position": position},
        )


def downgrade() -> None:
    op.drop_index("ix_llm_provider_routes_route_position", table_name="llm_provider_routes")
    op.drop_index("ix_llm_provider_routes_provider_id", table_name="llm_provider_routes")
    op.drop_table("llm_provider_routes")
