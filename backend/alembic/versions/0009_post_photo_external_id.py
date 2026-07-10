"""posts: photo_external_id (id сообщения-картинки — для замены изображения через edit_post)

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("photo_external_id", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("posts", "photo_external_id")
