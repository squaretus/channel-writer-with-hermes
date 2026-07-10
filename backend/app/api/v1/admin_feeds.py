"""Админ-роутер RSS-источников: CRUD."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...database import get_session
from ...schemas.feed import FeedCreate, FeedOut, FeedUpdate
from ...services import feeds as svc

router = APIRouter(prefix="/admin", tags=["feeds"])


@router.get("/feeds", response_model=list[FeedOut])
async def list_feeds(
    q: str | None = Query(None, description="поиск по url и названию (ilike)"),
    session: AsyncSession = Depends(get_session),
):
    return await svc.list_feeds(session, q=q)


@router.post("/feeds", response_model=FeedOut, status_code=201)
async def create_feed(body: FeedCreate, session: AsyncSession = Depends(get_session)):
    return await svc.create_feed(session, body)


@router.patch("/feeds/{feed_id}", response_model=FeedOut)
async def update_feed(feed_id: uuid.UUID, body: FeedUpdate, session: AsyncSession = Depends(get_session)):
    f = await svc.update_feed(session, feed_id, body)
    if f is None:
        raise HTTPException(status_code=404, detail="лента не найдена")
    return f


@router.delete("/feeds/{feed_id}", status_code=204)
async def delete_feed(feed_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    if not await svc.delete_feed(session, feed_id):
        raise HTTPException(status_code=404, detail="лента не найдена")
