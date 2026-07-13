"""Действия над постами, общие для admin-API и MCP-тулов: удаление из канала + БД, правка текста
в канале + БД, возврат новостей-источников в оборот. Граница сети — только ``app.telegram.bot``
(тесты мокают его функции); БД — через переданную session."""
from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models.message import Message
from ..models.post import Post
from ..models.post_source import PostSource
from ..telegram import bot as tg_bot
from . import posts as posts_svc


class PostingNotConfigured(RuntimeError):
    """Постинг в канал не настроен (нет tg_bot_token/tg_target_channel) — конфликт состояния (409)."""


class PostNotEditable(RuntimeError):
    """Пост нельзя править в канале (нет external_id) — необрабатываемая сущность (422)."""


def channel_message_ids(post: Post) -> list[int]:
    """PURE: id сообщений поста в канале, которые надо удалить, — external_id + photo_external_id.
    Дедуп (у фото+подпись они равны), None/нечисловые пропускаем."""
    out: list[int] = []
    for raw in (post.external_id, post.photo_external_id):
        try:
            mid = int(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if mid not in out:
            out.append(mid)
    return out


async def delete_channel_messages(message_ids: list[int]) -> list[str]:
    """Удалить сообщения из канала ботом, best-effort: неудача одного (например, посту >48ч —
    Telegram запрещает) не прерывает остальные. Возвращает warnings по каждому провалу."""
    token, channel = settings.tg_bot_token, settings.tg_target_channel
    if not message_ids:
        return []
    if not token or not channel:
        return ["постинг не настроен (нет tg_bot_token/tg_target_channel) — из канала не удалено"]
    warnings: list[str] = []
    for mid in message_ids:
        try:
            await tg_bot.delete_message(token, channel, mid)
        except Exception as e:  # noqa: BLE001 — best-effort, отчитываемся warning'ом
            warnings.append(f"сообщение {mid} не удалено из канала: {e}")
    return warnings


async def release_sources(session: AsyncSession, post_id: uuid.UUID) -> int:
    """ВСЕ новости-источники поста → pending (тема возвращается в оборот). Без commit —
    коммитит вызывающий. Возвращает число обновлённых."""
    stmt = (
        update(Message)
        .where(Message.id.in_(select(PostSource.message_id).where(PostSource.post_id == post_id)))
        .values(status="pending")
    )
    res = await session.execute(stmt)
    return res.rowcount or 0


async def hard_delete_post(session: AsyncSession, post: Post) -> list[str]:
    """Полное удаление поста из админки: опубликованный — удалить оба сообщения из канала
    (best-effort) и вернуть источники в pending; затем стереть строку из БД (post_sources каскадом).
    Черновик/прочие — только строка БД, канал и статусы новостей не трогаем.
    В отличие от MCP delete_post (soft, status='deleted') запись НЕ сохраняется."""
    warnings: list[str] = []
    if post.status == "posted":
        warnings = await delete_channel_messages(channel_message_ids(post))
        await release_sources(session, post.id)
    await session.delete(post)
    await session.commit()
    return warnings


# Лимит обычного текстового сообщения Telegram (caption-лимит — tg_bot.TG_CAPTION_LIMIT = 1024).
TG_TEXT_LIMIT = 4096


def channel_text_too_long(text: str) -> str | None:
    """MCP-граница (save_draft/publish): текст, который уйдёт в канал, длиннее лимита Telegram →
    сообщение об ошибке для тула, иначе None. Пустоту тут не гейтим (у тулов свои сценарии) —
    только жёсткий лимит, чтобы отказать ДО реальной отправки, а не глушить обрезкой у бота."""
    if len(text) > TG_TEXT_LIMIT:
        return f"текст длиннее лимита Telegram {TG_TEXT_LIMIT} символов (сейчас {len(text)})"
    return None


def validate_post_text(post: Post, text: str) -> None:
    """Правила правки текста поста (admin PATCH): ValueError → 422 у роута.

    Пустой текст запрещён; длину проверяем по тому, что РЕАЛЬНО уйдёт в канал
    (strip_for_channel), т.к. bot.py молча режет caption до 1024 — отказываем ДО бота."""
    # Локальный импорт: app.mcp.helpers на уровне модуля затянул бы app.mcp → tools → цикл.
    from app.mcp.helpers import _post_layout
    from app.telegram.normalize import strip_for_channel

    cleaned = strip_for_channel(text)
    if not cleaned.strip():
        raise ValueError("текст поста не может быть пустым")
    if len(cleaned) > TG_TEXT_LIMIT:
        raise ValueError(
            f"текст длиннее лимита Telegram {TG_TEXT_LIMIT} символов (сейчас {len(cleaned)})"
        )
    if (
        post.status == "posted"
        and _post_layout(post) == "photo+caption"
        and len(cleaned) > tg_bot.TG_CAPTION_LIMIT
    ):
        raise ValueError(
            f"у поста layout «фото+подпись»: подпись ≤{tg_bot.TG_CAPTION_LIMIT} символов "
            f"(сейчас {len(cleaned)}) — иначе Telegram молча обрежет её"
        )


async def refresh_preview_url(post: Post) -> str | None:
    """Перезалить локальную картинку поста-с-превью на публичный хост (uguu-ссылка протухает) —
    чтобы правка текста не сбросила картинку сверху. Нет локального файла / заливка не удалась →
    None (вызывающий оставляет прежний preview_url). Общий путь admin edit_posted_text и MCP edit_post."""
    import os

    local = posts_svc.draft_media_path(post)
    if local and os.path.isfile(local):
        return await tg_bot.upload_image_public(local)
    return None


async def edit_posted_text(session: AsyncSession, post: Post, text: str) -> None:
    """Правка ТЕКСТА опубликованного поста: сначала канал, потом БД (ошибка Telegram → RuntimeError,
    БД не трогаем). Переиспользует bot.edit_post (text → caption → plain; у фото+подпись caption
    режется до 1024). Для поста-с-превью перезаливаем локальную картинку (uguu-ссылка протухает),
    чтобы правка текста не сбросила картинку сверху — как в MCP edit_post."""
    # Локальный импорт: app.mcp.helpers на уровне модуля затянул бы app.mcp → tools → циклический импорт.
    from app.mcp.helpers import _post_preview_url
    from app.telegram.normalize import strip_for_channel

    token, channel = settings.tg_bot_token, settings.tg_target_channel
    if not token or not channel:
        raise PostingNotConfigured("постинг не настроен (нет tg_bot_token/tg_target_channel)")
    if not post.external_id:
        raise PostNotEditable("у поста нет external_id — в канале править нечего")

    new_text = strip_for_channel(text)
    lp = _post_preview_url(post)
    if lp is not None:
        fresh = await refresh_preview_url(post)
        if fresh:
            lp = fresh
    try:
        await tg_bot.edit_post(token, channel, int(post.external_id), new_text, link_preview_url=lp)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"обновление текста в канале не удалось: {e}") from e
    post.text = new_text
    await session.commit()
