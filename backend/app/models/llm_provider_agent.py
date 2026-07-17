"""Assignment of a provider to a physical Hermes agent instance."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from uuid6 import uuid7

from ..database import Base

if TYPE_CHECKING:
    from .llm_provider import LlmProvider


class LlmProviderAgent(Base):
    __tablename__ = "llm_provider_agents"
    __table_args__ = (
        UniqueConstraint("provider_id", "agent_key", name="uq_llm_provider_agent"),
        Index("ix_llm_provider_agents_agent_provider", "agent_key", "provider_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("llm_providers.id", ondelete="CASCADE"), index=True
    )
    agent_key: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    provider: Mapped["LlmProvider"] = relationship(back_populates="agent_access")
