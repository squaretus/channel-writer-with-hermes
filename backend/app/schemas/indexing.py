"""Схемы вкладки «Индексация»: статус индексатора + история прогонов (indexing_runs)."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class IndexingStatus(BaseModel):
    embedding_provider: str | None
    embedding_model: str | None
    collection: str | None
    qdrant_ok: bool
    backlog: int


class IndexingRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    status: str
    messages_indexed: int
    posted_reindexed: int
    chunks: int
    model: str | None
    collection: str | None
    backlog_before: int
    error: str = ""


class IndexingOverviewOut(BaseModel):
    status: IndexingStatus
    runs: list[IndexingRunOut]


class IndexingRunTrigger(BaseModel):
    ok: bool
    queued: bool
    detail: str


class BackfillResult(BaseModel):
    ok: bool
    updated: int
