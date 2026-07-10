"""Превью черновика владельцу = РОВНО 2 сообщения (шапка + пост с источниками).

Причина (регресс 10.07.2026): раньше платформа слала ТРИ сообщения (шапка / пост / источник+CTA),
плюс модель добавляла свой отчёт — итого 4 сообщения на каждый черновик (расход/шум). Нужно 2:
1) шапка «Предложение нового поста» + draft_id + Тема (summary);
2) сам пост (HTML-рендер) с источниками в конце.
Границу Telegram (send_message) мокаем, md_to_html — реальный (pure).
"""
import pytest

from app.mcp import helpers
from app.telegram import bot as tg_bot


@pytest.fixture
def _capture(monkeypatch):
    """Замокать токен/чат и перехватить все send_message; вернуть список (text, kwargs)."""
    from app.config import settings

    monkeypatch.setattr(settings, "tg_bot_token", "T", raising=False)
    monkeypatch.setattr(settings, "tg_home_channel", "@owner", raising=False)

    calls: list[tuple[str, dict]] = []

    async def fake_send(_token, _chat, text, **kwargs):
        calls.append((text, kwargs))
        return "1"

    monkeypatch.setattr(tg_bot, "send_message", fake_send)
    return calls


@pytest.mark.asyncio
async def test_notify_sends_exactly_two_messages(_capture):
    ok = await helpers._notify_owner_draft(
        "019f4d31-14d2-7e0c-8dda-ed4643330622",
        "🎯 **Заголовок**\n\nтело поста",
        True,
        ["https://example.com/a"],
        summary="Про важную тему X",
    )
    assert ok is True
    assert len(_capture) == 2, f"ожидали 2 сообщения, получили {len(_capture)}"


@pytest.mark.asyncio
async def test_header_message_has_draft_id_and_topic(_capture):
    await helpers._notify_owner_draft(
        "019f4d31-14d2-7e0c-8dda-ed4643330622",
        "🎯 **Заголовок**\n\nтело поста",
        False,
        [],
        summary="Про важную тему X",
    )
    header = _capture[0][0]
    assert "Предложение нового поста" in header
    assert "019f4d31-14d2-7e0c-8dda-ed4643330622" in header  # полный draft_id, не обрезок
    assert "Про важную тему X" in header  # Тема = summary


@pytest.mark.asyncio
async def test_post_message_carries_body_and_sources(_capture):
    await helpers._notify_owner_draft(
        "019f4d31-14d2-7e0c-8dda-ed4643330622",
        "🎯 **Заголовок**\n\nтело поста",
        False,
        ["https://example.com/a"],
        summary="тема",
    )
    body = _capture[1][0]
    assert "тело поста" in body
    assert "https://example.com/a" in body  # источник в конце ТОГО ЖЕ сообщения


@pytest.mark.asyncio
async def test_edited_header_wording(_capture):
    await helpers._notify_owner_draft(
        "019f4d31-14d2-7e0c-8dda-ed4643330622", "текст", False, [], summary="t", edited=True
    )
    assert "обновлён" in _capture[0][0].lower()
