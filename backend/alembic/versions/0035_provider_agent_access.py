"""Replace special LLM routes with provider-to-agent access.

Revision ID: 0035
Revises: 0034
"""

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op
from uuid6 import uuid7

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_provider_agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("agent_key", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["provider_id"], ["llm_providers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id", "agent_key", name="uq_llm_provider_agent"),
    )
    op.create_index(
        "ix_llm_provider_agents_provider_id", "llm_provider_agents", ["provider_id"]
    )
    op.create_index(
        "ix_llm_provider_agents_agent_provider",
        "llm_provider_agents",
        ["agent_key", "provider_id"],
    )

    connection = op.get_bind()
    provider_ids = connection.execute(sa.text("SELECT id FROM llm_providers")).scalars()
    for provider_id in provider_ids:
        for agent_key in ("personal", "editorial"):
            connection.execute(
                sa.text(
                    "INSERT INTO llm_provider_agents (id, provider_id, agent_key) "
                    "VALUES (:id, :provider_id, :agent_key)"
                ),
                {"id": uuid7(), "provider_id": provider_id, "agent_key": agent_key},
            )

    op.drop_index("ix_llm_provider_routes_route_position", table_name="llm_provider_routes")
    op.drop_index("ix_llm_provider_routes_provider_id", table_name="llm_provider_routes")
    op.drop_table("llm_provider_routes")


def downgrade() -> None:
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
    memberships = connection.execute(
        sa.text(
            "SELECT DISTINCT a.provider_id, a.agent_key, p.position "
            "FROM llm_provider_agents a JOIN llm_providers p ON p.id = a.provider_id "
            "WHERE COALESCE(p.category, 'chat') = 'chat'"
        )
    )
    for provider_id, agent_key, position in memberships:
        route = "general" if agent_key == "personal" else "editorial"
        certification = "downgrade-migration" if route == "editorial" else ""
        connection.execute(
            sa.text(
                "INSERT INTO llm_provider_routes "
                "(id, provider_id, route, position, certified_eval_revision, certified_at) "
                "VALUES (:id, :provider_id, :route, :position, :certification, :certified_at) "
                "ON CONFLICT (provider_id, route) DO NOTHING"
            ),
            {
                "id": uuid7(),
                "provider_id": provider_id,
                "route": route,
                "position": position,
                "certification": certification,
                "certified_at": (
                    datetime.now(timezone.utc) if route == "editorial" else None
                ),
            },
        )

    op.drop_index("ix_llm_provider_agents_agent_provider", table_name="llm_provider_agents")
    op.drop_index("ix_llm_provider_agents_provider_id", table_name="llm_provider_agents")
    op.drop_table("llm_provider_agents")
