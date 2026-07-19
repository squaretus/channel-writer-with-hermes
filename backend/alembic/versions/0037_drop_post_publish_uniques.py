"""Снять unique с posts.editorial_run_id и posts.autopublish_key: «один пост за час» держал крон,
а не БД-констрейнт; двойной идентичный пост ловит дедуп по posted. Убирает блоки run_closed/
slot_already_reserved.

Revision ID: 0037
Revises: 0036
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("posts_editorial_run_id_key", "posts", type_="unique")
    op.drop_constraint("posts_autopublish_key_key", "posts", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint("posts_autopublish_key_key", "posts", ["autopublish_key"])
    op.create_unique_constraint("posts_editorial_run_id_key", "posts", ["editorial_run_id"])
