"""Общие действия над постами (admin-ручки + MCP): pure channel_message_ids, best-effort удаление
из канала, жёсткое удаление, правка текста. Граница сети (app.telegram.bot) — моки."""
import types
import uuid

import pytest

from app.config import settings
from app.services import post_actions as pa


def _post(status="posted", external_id="10", photo_external_id=None, media=None, text="старый"):
    return types.SimpleNamespace(
        id=uuid.uuid4(), status=status, external_id=external_id,
        photo_external_id=photo_external_id, media=media or [], text=text,
    )


class _FakeSession:
    def __init__(self):
        self.deleted = []
        self.committed = False

    async def delete(self, obj):
        self.deleted.append(obj)

    async def commit(self):
        self.committed = True


# --- channel_text_too_long (pure, MCP-граница) ---

def test_channel_text_too_long_within_limit():
    """Текст в пределах 4096 → None (тул продолжает работу)"""
    assert pa.channel_text_too_long("x" * pa.TG_TEXT_LIMIT) is None


def test_channel_text_too_long_over_limit():
    """Текст длиннее 4096 → сообщение об ошибке (тул откажет ДО реальной отправки)"""
    msg = pa.channel_text_too_long("x" * (pa.TG_TEXT_LIMIT + 1))
    assert msg and "лимит" in msg


# --- channel_message_ids (pure) ---

def test_channel_ids_two_messages():
    """Длинный пост фото+текст: два разных сообщения → удаляем оба"""
    assert pa.channel_message_ids(_post(external_id="10", photo_external_id="9")) == [10, 9]


def test_channel_ids_photo_caption_dedup():
    """Фото+подпись: photo_external_id == external_id → одно удаление, не два"""
    assert pa.channel_message_ids(_post(external_id="7", photo_external_id="7")) == [7]


def test_channel_ids_none_and_garbage_skipped():
    """Черновик без external_id → пусто; нечисловой id → пропущен"""
    assert pa.channel_message_ids(_post(external_id=None)) == []
    assert pa.channel_message_ids(_post(external_id="abc", photo_external_id="5")) == [5]


# --- delete_channel_messages (граница — bot) ---

async def test_delete_channel_best_effort(monkeypatch):
    """Один удалился, второй упал (>48ч) → оба вызова сделаны, один warning"""
    monkeypatch.setattr(settings, "tg_bot_token", "T")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    calls = []

    async def fake_delete(_t, _c, mid):
        calls.append(mid)
        if mid == 9:
            raise RuntimeError("message can't be deleted")
        return True

    monkeypatch.setattr(pa.tg_bot, "delete_message", fake_delete)
    warnings = await pa.delete_channel_messages([10, 9])
    assert calls == [10, 9]
    assert len(warnings) == 1 and "9" in warnings[0]


async def test_delete_channel_not_configured(monkeypatch):
    """Нет token/channel → warning «не настроен», бот не вызывается"""
    monkeypatch.setattr(settings, "tg_bot_token", "")

    async def boom(*_a):
        raise AssertionError("бот не должен вызываться")

    monkeypatch.setattr(pa.tg_bot, "delete_message", boom)
    warnings = await pa.delete_channel_messages([10])
    assert warnings and "не настроен" in warnings[0]


# --- hard_delete_post ---

async def test_hard_delete_draft_skips_channel(monkeypatch):
    """Черновик: канал не трогаем, источники не трогаем — только строка БД"""
    async def boom(*_a, **_k):
        raise AssertionError("для черновика канал/источники не трогаем")

    monkeypatch.setattr(pa, "delete_channel_messages", boom)
    monkeypatch.setattr(pa, "release_sources", boom)
    session, post = _FakeSession(), _post(status="draft", external_id=None)
    warnings = await pa.hard_delete_post(session, post)
    assert warnings == []
    assert session.deleted == [post] and session.committed


async def test_hard_delete_posted_cleans_db_even_if_channel_fails(monkeypatch):
    """Опубликованный с упавшим ботом: warnings отданы, источники освобождены, строка всё равно удалена"""
    released = []

    async def fake_delete_msgs(ids):
        return [f"сообщение {ids[0]} не удалено из канала: >48ч"]

    async def fake_release(_s, post_id):
        released.append(post_id)
        return 2

    monkeypatch.setattr(pa, "delete_channel_messages", fake_delete_msgs)
    monkeypatch.setattr(pa, "release_sources", fake_release)
    session, post = _FakeSession(), _post(status="posted")
    warnings = await pa.hard_delete_post(session, post)
    assert warnings and ">48ч" in warnings[0]
    assert released == [post.id]
    assert session.deleted == [post] and session.committed


# --- edit_posted_text ---

async def test_edit_posted_text_updates_channel_then_db(monkeypatch):
    """Успех: бот отредактировал → post.text обновлён (strip_for_channel), commit сделан"""
    monkeypatch.setattr(settings, "tg_bot_token", "T")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    edits = []

    async def fake_edit(_t, _c, mid, text, *, link_preview_url=None):
        edits.append((mid, text, link_preview_url))
        return True

    monkeypatch.setattr(pa.tg_bot, "edit_post", fake_edit)
    session, post = _FakeSession(), _post(external_id="42")
    await pa.edit_posted_text(session, post, "Новый текст")
    assert edits == [(42, "Новый текст", None)]
    assert post.text == "Новый текст" and session.committed


async def test_edit_posted_text_keeps_db_on_channel_error(monkeypatch):
    """Ошибка Telegram → RuntimeError наружу, текст в БД НЕ изменён, commit не сделан"""
    monkeypatch.setattr(settings, "tg_bot_token", "T")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")

    async def fake_edit(*_a, **_k):
        raise RuntimeError("Bad Request")

    monkeypatch.setattr(pa.tg_bot, "edit_post", fake_edit)
    session, post = _FakeSession(), _post(external_id="42", text="старый")
    with pytest.raises(RuntimeError):
        await pa.edit_posted_text(session, post, "Новый текст")
    assert post.text == "старый" and not session.committed


# --- refresh_preview_url (перезалив картинки-превью, общий для admin/MCP) ---

async def test_refresh_preview_url_reuploads_local_image(monkeypatch, tmp_path):
    """Локальный файл на месте → перезаливаем на публичный хост, возвращаем свежий URL"""
    f = tmp_path / "pic.jpg"
    f.write_bytes(b"x")
    monkeypatch.setattr(pa.posts_svc, "draft_media_path", lambda _p: str(f))

    async def fake_upload(_path):
        return "https://uguu.se/fresh.jpg"

    monkeypatch.setattr(pa.tg_bot, "upload_image_public", fake_upload)
    assert await pa.refresh_preview_url(_post()) == "https://uguu.se/fresh.jpg"


async def test_refresh_preview_url_none_without_local_file(monkeypatch):
    """Нет локального файла → None (вызывающий оставит прежний preview_url), заливка не зовётся"""
    monkeypatch.setattr(pa.posts_svc, "draft_media_path", lambda _p: None)

    async def boom(_path):
        raise AssertionError("без локального файла заливать нечего")

    monkeypatch.setattr(pa.tg_bot, "upload_image_public", boom)
    assert await pa.refresh_preview_url(_post()) is None


async def test_edit_posted_text_not_configured_raises_typed(monkeypatch):
    """Нет token/channel → PostingNotConfigured (роут отдаст 409, а НЕ 502): это не Bad Gateway"""
    monkeypatch.setattr(settings, "tg_bot_token", "")
    session, post = _FakeSession(), _post(external_id="42")
    with pytest.raises(pa.PostingNotConfigured):
        await pa.edit_posted_text(session, post, "Новый текст")
    assert not session.committed


async def test_edit_posted_text_no_external_id_raises_typed(monkeypatch):
    """Постинг настроен, но у поста нет external_id → PostNotEditable (роут отдаст 422)"""
    monkeypatch.setattr(settings, "tg_bot_token", "T")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    session, post = _FakeSession(), _post(external_id=None)
    with pytest.raises(pa.PostNotEditable):
        await pa.edit_posted_text(session, post, "Новый текст")
    assert not session.committed
