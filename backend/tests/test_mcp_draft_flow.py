"""Флоу черновиков (09.07.2026): авто-превью владельцу отдельными сообщениями, адресация по
draft_id, гард от поста-сироты в publish. Границы (бот/БД) — фейки.

Зачем: раньше модель ПЕРЕПЕЧАТЫВАЛА пост в отчёт и в publish → контекст пух до 22k токенов
(402/400 у провайдеров), а перепечатка ломала символы («провёл»→«провўл», «▶️»→«→¥»)."""
import types
import uuid

import pytest

from app.config import settings
from app.mcp.helpers import _notify_owner_draft, _resolve_draft


class _Session:
    def __init__(self, post=None):
        self._post = post

    async def get(self, _model, _pid):
        return self._post


def _draft(status="draft"):
    return types.SimpleNamespace(id=uuid.uuid4(), status=status, text="т", media=[])


# --- _resolve_draft: адресация по draft_id или последний ---


async def test_resolve_draft_by_id():
    d = _draft()
    draft, err = await _resolve_draft(_Session(post=d), str(d.id))
    assert draft is d and err is None


async def test_resolve_draft_rejects_garbage_and_non_draft():
    """Мусорный id и пост в другом статусе → понятная ошибка (не молчаливый latest)"""
    _, err = await _resolve_draft(_Session(), "не-uuid")
    assert err and "неверный draft_id" in err
    _, err2 = await _resolve_draft(_Session(post=_draft(status="posted")), str(uuid.uuid4()))
    assert err2 and "не найден" in err2


async def test_resolve_draft_falls_back_to_latest(monkeypatch):
    from app.services import posts as posts_svc

    d = _draft()

    async def fake_latest(_s):
        return d

    monkeypatch.setattr(posts_svc, "latest_draft", fake_latest)
    draft, err = await _resolve_draft(_Session(), None)
    assert draft is d and err is None

    async def fake_none(_s):
        return None

    monkeypatch.setattr(posts_svc, "latest_draft", fake_none)
    draft, err = await _resolve_draft(_Session(), None)
    assert draft is None and "нет черновика" in err


# --- _notify_owner_draft: РОВНО два сообщения владельцу (шапка + пост с источниками) ---


class _FakeBot:
    def __init__(self, fail_html=False):
        self.sent: list[tuple[str, str | None]] = []  # (text, parse_mode)
        self.fail_html = fail_html

    async def send_message(self, _token, _chat, text, *, disable_preview=False,
                           parse_mode="HTML", link_preview_url=None):
        if self.fail_html and parse_mode == "HTML":
            raise RuntimeError("bad html")
        self.sent.append((text, parse_mode))
        return "1"

    def md_to_html(self, text):
        return f"<b>{text}</b>"


async def test_notify_sends_two_messages_head_and_post(monkeypatch):
    """РОВНО 2 сообщения: шапка (draft_id + Тема + статус картинки) → сам пост с источником в конце.
    Не 4 (было: шапка/пост/источник+CTA + отчёт модели) — превью шлёт платформа, модель молчит."""
    from app.mcp import helpers

    bot = _FakeBot()
    monkeypatch.setattr(helpers, "tg_bot", bot)
    monkeypatch.setattr(settings, "tg_bot_token", "t")
    monkeypatch.setattr(settings, "tg_home_channel", "42")

    did = uuid.uuid4()
    ok = await _notify_owner_draft(did, "Пост", True, ["https://src.io/a"], summary="Тема поста")
    assert ok is True
    assert len(bot.sent) == 2
    head, post = bot.sent
    assert "Предложение нового поста" in head[0]
    assert str(did) in head[0] and "Тема поста" in head[0] and "Картинка:" in head[0]
    assert "Пост" in post[0] and "Источник: https://src.io/a" in post[0]  # источник в том же сообщении


async def test_notify_falls_back_to_plain_on_broken_html(monkeypatch):
    """Битый HTML-рендер → и шапка, и пост уходят plain-текстом, превью не теряется"""
    from app.mcp import helpers

    bot = _FakeBot(fail_html=True)
    monkeypatch.setattr(helpers, "tg_bot", bot)
    monkeypatch.setattr(settings, "tg_bot_token", "t")
    monkeypatch.setattr(settings, "tg_home_channel", "42")

    assert await _notify_owner_draft(uuid.uuid4(), "Пост", False, [], summary="t") is True
    kinds = [pm for _, pm in bot.sent]
    assert kinds == [None, None]  # оба plain: HTML-попытка упала → фолбэк на обоих сообщениях


async def test_notify_without_home_channel_returns_false(monkeypatch):
    """Личка не настроена → False (модель покажет пост сама), исключений нет"""
    monkeypatch.setattr(settings, "tg_home_channel", "")
    assert await _notify_owner_draft(uuid.uuid4(), "Пост", False, []) is False


# --- publish: пост-сирота (БД упала ПОСЛЕ отправки в канал) не теряется ---


class _CtxSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


async def test_publish_reports_warning_when_db_write_fails(monkeypatch):
    """Отправка в канал прошла, запись в БД упала → ok:true + url + warning (раньше пост-сирота
    выглядел как полная ошибка, хотя УЖЕ висел в канале)"""
    from app.mcp import registry
    from app.mcp.tools import publish as pub

    async def fake_existing(_s, mids):
        return mids

    async def fake_resolve(_m, _p):
        return None

    async def fake_send(_t, _c, _text, media_path=None):
        return types.SimpleNamespace(main_id="77", photo_id=None, preview_url=None)

    async def broken_create(*_a, **_k):
        raise RuntimeError("FK violation")

    async def fake_record(_name):
        return None

    monkeypatch.setattr(settings, "tg_bot_token", "t")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    monkeypatch.setattr(pub, "SessionLocal", lambda: _CtxSession())
    monkeypatch.setattr(pub, "_existing_message_ids", fake_existing)
    monkeypatch.setattr(pub, "_resolve_media_path", fake_resolve)
    monkeypatch.setattr(pub.tg_bot, "send_post", fake_send)
    monkeypatch.setattr(pub.posts_svc, "create_post", broken_create)
    monkeypatch.setattr(registry, "_record_usage", fake_record)

    res = await pub.publish("Пост")
    assert res["ok"] is True
    assert res["url"] and "77" in res["url"]
    assert "не записан в БД" in res["warning"]
    assert "post_id" not in res
