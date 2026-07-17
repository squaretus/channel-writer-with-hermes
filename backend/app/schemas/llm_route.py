"""Админские схемы LLM routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


LlmRouteName = Literal["general", "editorial"]


class LlmRouteMembershipIn(BaseModel):
    position: int | None = Field(default=None, ge=0, le=1000)


class LlmRouteCertificationIn(BaseModel):
    eval_revision: str = Field(min_length=3, max_length=100)


class LlmRouteMembershipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_id: uuid.UUID
    route: LlmRouteName
    position: int
    certified_eval_revision: str
    certified_at: datetime | None
    created_at: datetime
    provider_label: str
    provider_model: str

