"""Превью черновика владельцу = РОВНО ОДНО сообщение (шапка + пост + источники) и возврат message_id.

Регресс: раньше платформа слала 2–4 сообщения на черновик (шум/расход). Теперь одно; `_notify_owner_draft`
отдаёт Telegram message_id для reply-трекинга. Границу Telegram (send_message) мокаем, md_to_html — реальный.
"""
import pytest

from app.mcp import helpers
from app.telegram import bot as tg_bot

DRAFT_ID = "019f4d31-14d2-7e0c-8dda-ed4643330622"


@pytest.fixture
def _capture(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "tg_bot_token", "T", raising=False)
    monkeypatch.setattr(settings, "tg_home_channel", "@owner", raising=False)

    calls: list[tuple[str, dict]] = []

    async def fake_send(_token, _chat, text, **kwargs):
        calls.append((text, kwargs))
        return "901"

    monkeypatch.setattr(tg_bot, "send_message", fake_send)
    return calls


@pytest.mark.asyncio
async def test_notify_sends_exactly_one_message_and_returns_id(_capture):
    msg_id = await helpers._notify_owner_draft(
        DRAFT_ID, "тело поста", False, ["https://example.com/a"], summary="Про тему X"
    )
    assert len(_capture) == 1, f"ожидали 1 сообщение, получили {len(_capture)}"
    assert msg_id == "901"


@pytest.mark.asyncio
async def test_single_message_has_draft_id_topic_body_and_sources(_capture):
    await helpers._notify_owner_draft(
        DRAFT_ID, "тело поста", False, ["https://example.com/a"], summary="Про тему X"
    )
    msg = _capture[0][0]
    assert DRAFT_ID in msg
    assert "Предложение нового поста" in msg
    assert "Про тему X" in msg
    assert "тело поста" in msg
    assert "https://example.com/a" in msg


@pytest.mark.asyncio
async def test_edited_wording(_capture):
    await helpers._notify_owner_draft(DRAFT_ID, "текст", False, [], summary="t", edited=True)
    assert "обновлён" in _capture[0][0].lower()


@pytest.mark.asyncio
async def test_no_home_channel_returns_none(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "tg_bot_token", "T", raising=False)
    monkeypatch.setattr(settings, "tg_home_channel", "", raising=False)
    msg_id = await helpers._notify_owner_draft(DRAFT_ID, "текст", False, [], summary="t")
    assert msg_id is None
