"""Админ-роутер «Чатов с агентами»: переписка владельца с Hermes-ботом + cron-прогоны.
Читает SQLite state.db Hermes напрямую (общий том) — БЕЗ нашей БД; sqlite3 синхронный,
поэтому вызовы уходят в поток (asyncio.to_thread)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query

from ...config import HermesInstance, settings
from ...schemas.chat import ChatMessagesOut, ChatSessionsOut
from ...services import hermes_chat as svc

router = APIRouter(prefix="/admin/chat", tags=["admin-chat"])


@router.get("/sessions", response_model=ChatSessionsOut)
async def chat_sessions(instance: HermesInstance = Query("personal")):
    return await asyncio.to_thread(svc.list_sessions, settings.hermes_paths(instance).state_db)


@router.get("/sessions/{sid}/messages", response_model=ChatMessagesOut)
async def chat_messages(
    sid: str,
    instance: HermesInstance = Query("personal"),
    before_id: int | None = Query(None, description="курсор «Показать раньше»: id старше этого"),
    limit: int = Query(300, ge=1, le=500),
):
    res = await asyncio.to_thread(
        svc.get_messages, settings.hermes_paths(instance).state_db, sid, before_id, limit
    )
    if res is None:
        raise HTTPException(404, detail="сессия не найдена")
    return res
