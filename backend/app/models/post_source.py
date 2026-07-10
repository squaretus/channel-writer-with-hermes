"""Источники поста (has_many): пост может опираться на несколько новостей ленты.

Порядок источников = порядок вставки (id UUIDv7 монотонен), первый — главный (его картинка
идёт в пост, его url отдаётся в легаси-полях draft-тулов).
"""
from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from ..database import Base


class PostSource(Base):
    __tablename__ = "post_sources"
    __table_args__ = (UniqueConstraint("post_id", "message_id", name="uq_post_sources_post_message"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
