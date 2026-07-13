"""Серверные правила правки текста поста (validate_post_text + PATCH-роут): пустота, лимиты
Telegram (4096 текст / 1024 подпись у layout «фото+подпись»), статус draft|posted.
Раньше это гейтил только фронт (PostDialog) — API принимал пустой/сверхлимитный текст."""
import types
import uuid

import pytest
from fastapi import HTTPException

from app.services.post_actions import TG_TEXT_LIMIT, validate_post_text


def _post(status="posted", external_id="10", photo_external_id=None, media=None):
    return types.SimpleNamespace(
        id=uuid.uuid4(), status=status, external_id=external_id,
        photo_external_id=photo_external_id, media=media or [], text="старый",
    )


def test_empty_text_rejected():
    """Пустой/пробельный текст → ValueError (роут отдаст 422)"""
    for bad in ("", "   ", "\n\n"):
        with pytest.raises(ValueError):
            validate_post_text(_post(), bad)


def test_over_text_limit_rejected():
    """Текст длиннее 4096 (лимит текстового сообщения TG) → ValueError"""
    with pytest.raises(ValueError):
        validate_post_text(_post(), "x" * (TG_TEXT_LIMIT + 1))


def test_caption_limit_for_photo_caption_layout():
    """Layout «фото+подпись» (photo_external_id == external_id): подпись >1024 → ValueError,
    иначе bot.py молча обрежет её при editMessageCaption"""
    p = _post(external_id="7", photo_external_id="7")
    with pytest.raises(ValueError):
        validate_post_text(p, "x" * 1500)
    validate_post_text(p, "x" * 900)  # в лимите — ок


def test_photo_text_layout_allows_long_text():
    """Layout «фото+текст» (два сообщения): текст правится отдельным сообщением — лимит 4096, не 1024"""
    validate_post_text(_post(external_id="10", photo_external_id="9"), "x" * 1500)


def test_draft_allows_long_text_within_4096():
    """Черновик: caption-лимит не применяется (layout решится при публикации), 4096 — применяется"""
    validate_post_text(_post(status="draft", external_id=None), "x" * 1500)
    with pytest.raises(ValueError):
        validate_post_text(_post(status="draft", external_id=None), "x" * (TG_TEXT_LIMIT + 1))


# --- PATCH-роут: статус-правило (409) и маппинг ValueError → 422 ---


class _RouteSession:
    def __init__(self, post):
        self._post = post

    async def get(self, _model, _pid):
        return self._post


async def _call_patch(post, text):
    from app.api.v1.admin_posts import update_post_text
    from app.schemas.post import PostTextUpdate

    return await update_post_text(post.id, PostTextUpdate(text=text), _RouteSession(post))


async def test_patch_rejected_post_conflict():
    """Пост в статусе rejected/deleted/failed править нельзя → 409"""
    for status in ("rejected", "deleted", "failed"):
        with pytest.raises(HTTPException) as e:
            await _call_patch(_post(status=status), "новый текст")
        assert e.value.status_code == 409


async def test_patch_empty_text_maps_to_422():
    with pytest.raises(HTTPException) as e:
        await _call_patch(_post(status="posted"), "   ")
    assert e.value.status_code == 422


async def test_patch_posting_not_configured_maps_to_409(monkeypatch):
    """Опубликованный пост, но постинг не настроен (нет token) → 409, а НЕ 502 (не Bad Gateway)"""
    from app.config import settings

    monkeypatch.setattr(settings, "tg_bot_token", "")
    monkeypatch.setattr(settings, "tg_target_channel", "")
    with pytest.raises(HTTPException) as e:
        await _call_patch(_post(status="posted", external_id="42"), "Новый корректный текст")
    assert e.value.status_code == 409
