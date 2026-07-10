"""Админ-роутер сообщений: список (+period-фильтр) и SSE-лайв-стрим."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import settings
from ...database import SessionLocal, get_session
from ...schemas.message import MessageOut, MessageStatusUpdate
from ...services import messages as messages_svc
from ...services.sse import message_event_stream, sse_headers

router = APIRouter(prefix="/admin", tags=["messages"])

# Простой cap одновременных SSE-стримов (как в blik).
_active_streams = 0


@router.get("/messages", response_model=list[MessageOut])
async def list_messages(
    period: str | None = Query(None, description="пресет (1h/24h/7d) или JSON [startISO,endISO]"),
    account_id: uuid.UUID | None = Query(None),
    status: list[str] | None = Query(None, description="повторяемый: ?status=pending&status=rejected"),
    channel: list[str] | None = Query(None, description="повторяемый: channel_key"),
    limit: int = Query(200, gt=0, le=1000),
    session: AsyncSession = Depends(get_session),
):
    try:
        return await messages_svc.list_messages(
            session, period=period, account_id=account_id, status=status, channels=channel, limit=limit
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/messages/channels")
async def list_channels(session: AsyncSession = Depends(get_session)):
    """Опции фильтра «Источники»: уникальные каналы/ленты из ВСЕЙ таблицы (не из окна выборки)."""
    return await messages_svc.list_channels(session)


@router.patch("/messages/{message_id}", response_model=MessageOut)
async def update_message_status(
    message_id: uuid.UUID, body: MessageStatusUpdate, session: AsyncSession = Depends(get_session)
):
    """Inline-смена статуса новости из ленты. Ручные переходы — по MANUAL_TRANSITIONS (422 на запрещённый)."""
    try:
        msg = await messages_svc.apply_manual_status(session, message_id, body.status)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if msg is None:
        raise HTTPException(status_code=404, detail="message not found")
    return msg


@router.delete("/messages/{message_id}")
async def delete_message(message_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    try:
        ok = await messages_svc.delete_message(session, message_id)
    except ValueError as e:  # новость привязана к посту — конфликт, не удаляем
        raise HTTPException(status_code=409, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="message not found")
    return {"ok": True}


@router.get("/messages/stream")
async def stream_messages(request: Request, after: uuid.UUID | None = Query(None)):
    if _active_streams >= settings.sse_max_concurrent:
        raise HTTPException(status_code=429, detail="too many concurrent streams")

    if after is not None:
        cursor: uuid.UUID | None = after
    else:
        async with SessionLocal() as s:
            cursor = await messages_svc.latest_id(s)

    async def fetch_since(cur):
        async with SessionLocal() as s:
            return await messages_svc.messages_since(s, cur, limit=100)

    def serialize(m) -> dict:
        return MessageOut.model_validate(m).model_dump()

    async def gen():
        global _active_streams
        _active_streams += 1
        try:
            async for frame in message_event_stream(
                is_disconnected=request.is_disconnected,
                fetch_since=fetch_since,
                serialize=serialize,
                initial_cursor=cursor,
                interval=settings.sse_interval,
                max_seconds=settings.sse_max_seconds,
            ):
                yield frame
        finally:
            _active_streams -= 1

    return StreamingResponse(gen(), media_type="text/event-stream", headers=sse_headers())
