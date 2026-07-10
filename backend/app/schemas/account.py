"""Pydantic-схемы аккаунтов."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccountCreate(BaseModel):
    label: str
    bundle_dir: str
    account_ref: str
    use_proxy: bool = False
    proxy_type: str = ""


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    account_ref: str
    use_proxy: bool
    proxy_type: str
    status: str
    last_error: str | None
    tg_user_id: str | None
    tg_username: str | None
    added_at: datetime
    updated_at: datetime
