"""Админ-роутер витрины «Публикации»: листинг со списком источников, полное удаление (канал + БД),
правка текста (у опубликованных — и в канале ботом)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.mcp.helpers import _channel_post_url

from ...database import get_session
from ...models.message import Message
from ...models.post import Post
from ...schemas.post import PostOut, PostSourceOut, PostTextUpdate
from ...services import post_actions
from ...services import posts as posts_svc

router = APIRouter(prefix="/admin", tags=["posts"])


def _post_out(p: Post, msgs: list[Message]) -> PostOut:
    return PostOut(
        id=str(p.id),
        status=p.status,
        text=p.text,
        created_at=p.created_at,
        channel_url=_channel_post_url(p.target, p.external_id) if p.external_id else None,
        sources=[
            PostSourceOut(message_id=str(m.id), url=m.url or None, channel=m.channel_title or None)
            for m in msgs
        ],
        has_media=bool(p.photo_external_id) or bool(posts_svc.draft_media_path(p)),
        summary=p.summary,
        topics=list(p.topics or []),
    )


@router.get("/posts", response_model=list[PostOut])
async def list_posts(
    status: str | None = Query(None, description="draft | posted | … (пусто — все)"),
    limit: int = Query(200, gt=0, le=1000),
    session: AsyncSession = Depends(get_session),
):
    posts = await posts_svc.list_posts(session, status=status, limit=limit)
    smap = await posts_svc.sources_map(session, [p.id for p in posts])
    return [_post_out(p, smap.get(p.id, [])) for p in posts]


@router.delete("/posts/{post_id}")
async def delete_post(post_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    """ПОЛНОЕ удаление: опубликованный — из канала ботом (best-effort) + новости в «Ожидает»,
    затем строка стирается из БД. Черновик — только из БД. warnings — что не удалось в канале."""
    post = await session.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="пост не найден")
    warnings = await post_actions.hard_delete_post(session, post)
    return {"ok": True, "warnings": warnings}


@router.patch("/posts/{post_id}", response_model=PostOut)
async def update_post_text(
    post_id: uuid.UUID, body: PostTextUpdate, session: AsyncSession = Depends(get_session)
):
    """Правка ТОЛЬКО текста (draft | posted). У опубликованного — сначала в канале ботом
    (ненастроенный постинг → 409, нет external_id → 422, ошибка Telegram → 502, БД не трогаем),
    у черновика — просто в БД (как MCP edit_draft).
    Правила текста (пустота/лимиты Telegram) — validate_post_text → 422."""
    post = await session.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="пост не найден")
    if post.status not in ("draft", "posted"):
        raise HTTPException(
            status_code=409,
            detail=f"править можно только черновик или опубликованный пост (статус: {post.status})",
        )
    try:
        post_actions.validate_post_text(post, body.text)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if post.status == "posted" and post.external_id:
        try:
            await post_actions.edit_posted_text(session, post, body.text)
        except post_actions.PostingNotConfigured as e:
            raise HTTPException(status_code=409, detail=str(e))
        except post_actions.PostNotEditable as e:
            raise HTTPException(status_code=422, detail=str(e))
        except RuntimeError as e:
            raise HTTPException(status_code=502, detail=str(e))
    else:
        post.text = body.text
        await session.commit()
    msgs = (await posts_svc.sources_map(session, [post.id])).get(post.id, [])
    return _post_out(post, msgs)
