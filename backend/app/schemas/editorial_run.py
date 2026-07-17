"""Read-only формы наблюдаемости редакционных slots."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class EditorialRunListOut(BaseModel):
    id: uuid.UUID
    kind: str
    origin: str
    slot_started_at: datetime
    status: str
    outcome: str
    decision: str
    model_route: str
    dedup_verdict: str
    publish_attempts: int
    candidate_count: int
    post_id: uuid.UUID | None
    post_url: str | None
    opened_at: datetime
    closed_at: datetime | None


class EditorialRunDetailOut(EditorialRunListOut):
    candidates_shown: list
    feed_shape: dict
    selected_message_ids: list
    rationale: str
    rejections: list
    research_evidence: list
    shadow_preview_text: str
    shadow_preview_sources: list
    shadow_preview_media_path: str
    image_receipt: dict | None
    error: str


class EditorialStatusOut(BaseModel):
    enabled: bool
    reason: str
    current_or_latest: EditorialRunListOut | None
