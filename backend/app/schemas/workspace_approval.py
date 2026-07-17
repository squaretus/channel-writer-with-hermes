from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


WorkspaceOperation = Literal["workspace_write", "workspace_delete", "workspace_exec"]


class WorkspaceApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    operation: WorkspaceOperation
    payload: dict[str, Any]
    payload_hash: str
    summary: str
    status: str
    decision_reason: str
    requested_at: datetime
    decided_at: datetime | None
    expires_at: datetime


class WorkspaceApprovalDecision(BaseModel):
    reason: str = Field(default="", max_length=1000)
