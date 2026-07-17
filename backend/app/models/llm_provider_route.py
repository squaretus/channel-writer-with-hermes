"""Независимое членство LLM-провайдера в general/editorial маршрутах."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid6 import uuid7

from ..database import Base


class LlmProviderRoute(Base):
    __tablename__ = "llm_provider_routes"
    __table_args__ = (
        UniqueConstraint("provider_id", "route", name="uq_llm_provider_route"),
        Index("ix_llm_provider_routes_route_position", "route", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("llm_providers.id", ondelete="CASCADE"), index=True
    )
    route: Mapped[str] = mapped_column(String(20))  # general | editorial
    position: Mapped[int] = mapped_column(Integer, default=0)
    certified_eval_revision: Mapped[str] = mapped_column(String(100), default="")
    certified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    provider = relationship("LlmProvider")

