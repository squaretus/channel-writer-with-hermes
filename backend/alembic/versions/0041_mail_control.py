"""mail_control: рубильник недельного разбора почты в БД вместо env-флага

Прецедент — editorial_agent_control: операционные переключатели владельца живут в базе и меняются
из админки, а не правкой .env с рестартом.

Revision ID: 0041
Revises: 0040
"""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mail_control",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hygiene_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("mail_control")
