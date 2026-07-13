"""Схемы вкладки «Индексация»: статус индексатора + история прогонов (indexing_runs)."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class IndexingStatus(BaseModel):
    embedding_provider: str | None  # активный embedding-провайдер (или None → вектор не настроен)
    embedding_model: str | None
    collection: str | None  # коллекция Qdrant текущей модели (из последнего прогона)
    qdrant_ok: bool  # отвечает ли Qdrant (qdrant:6333 в compose-сети)
    backlog: int  # сколько новостей ждёт (пере)индексации


class IndexingRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    started_at: datetime
    finished_at: datetime | None
    status: str  # ok | skipped | error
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
    queued: bool  # false — прогон уже был в очереди (не дублируем)
    detail: str


class BackfillResult(BaseModel):
    ok: bool
    updated: int  # скольким постам проставлен title из источника
