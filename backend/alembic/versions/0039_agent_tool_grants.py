"""agent_tool_grants: владельческий выключатель MCP-тулов поверх потолка из profiles.py

Строка появляется ТОЛЬКО когда владелец что-то поменял: отсутствие строки = тул включён.
Гранты умеют лишь сужать потолок, заданный кодом, — расширить права через эту таблицу нельзя.

Revision ID: 0039
Revises: 0038
"""

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_tool_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile", sa.String(length=40), nullable=False),
        sa.Column("tool", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("profile", "tool", name="uq_agent_tool_grants_profile_tool"),
    )
    op.create_index("ix_agent_tool_grants_profile", "agent_tool_grants", ["profile"])


def downgrade() -> None:
    op.drop_index("ix_agent_tool_grants_profile", table_name="agent_tool_grants")
    op.drop_table("agent_tool_grants")
