"""Схемы дашборда «Использование»: свод по провайдерам + таймлайн + последние запросы."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UsageSummaryItem(BaseModel):
    provider_id: uuid.UUID | None  # None — провайдер удалён (история со снапшот-лейблом)
    provider_label: str
    requests: int
    errors: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class UsageTimelinePoint(BaseModel):
    ts: datetime
    label: str
    total_tokens: int
    requests: int


class UsageRecentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    provider_label: str
    model: str
    source: str
    status_code: int
    streamed: bool
    latency_ms: int | None
    prompt_tokens: int | None
    completion_tokens: int | None
    error_detail: str = ""  # текст ошибки (в т.ч. in-stream при статусе 200); пусто — ок
    has_bodies: bool = False  # есть тела запроса/ответа → деталка покажет «что произошло»


class UsageDetailOut(BaseModel):
    """Деталка запроса (клик по строке «Последних запросов»): мета + полные тела.
    Тела непустые только у ошибок — успешные пишутся без них (решение владельца)."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    provider_label: str
    model: str
    source: str
    status_code: int
    streamed: bool
    latency_ms: int | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    error_detail: str = ""
    request_body: str = ""
    response_body: str = ""


class LlmUsageOut(BaseModel):
    bucket: str  # hour | day — гранулярность таймлайна (по длине периода)
    summary: list[UsageSummaryItem]
    timeline: list[UsageTimelinePoint]
    recent: list[UsageRecentItem]
