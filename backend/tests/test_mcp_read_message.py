"""MCP read_message: полный текст новости по id (в списках text обрезан до 300 — превью).

Причина тула (08.07.2026): длинную TG-новость агент не мог дочитать — get_pending даёт 300 символов,
а t.me-ссылку read_url намеренно отбивает (там заглушка «вступить в канал»). Полный текст есть в БД.
"""
import types
import uuid
from datetime import datetime, timezone

import pytest

from app.mcp.helpers import _msg_dict

LONG_TEXT = "Очень длинный текст новости. " * 30  # ~870 символов


def _msg(text=LONG_TEXT):
    return types.SimpleNamespace(
        id=uuid.uuid4(), channel_title="Канал", channel_key="tg:ch", source_type="tg",
        title="Заголовок", text=text, url="https://t.me/ch/1", media=[],
        received_at=datetime.now(timezone.utc), status="pending",
    )


class _FakeSession:
    def __init__(self, msg):
        self._msg = msg

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, _model, _mid):
        return self._msg


def _patch(monkeypatch, msg):
    from app.mcp import registry
    from app.mcp.tools import read_message as rm

    async def fake_record(_name):
        return None

    monkeypatch.setattr(rm, "SessionLocal", lambda: _FakeSession(msg))
    monkeypatch.setattr(registry, "_record_usage", fake_record)


def test_msg_dict_marks_truncated_preview():
    """Списковое превью: text режется до 300, text_truncated=true — сигнал агенту звать read_message"""
    d = _msg_dict(_msg())
    assert len(d["text"]) == 300
    assert d["text_truncated"] is True
    assert _msg_dict(_msg(text="коротко"))["text_truncated"] is False


@pytest.mark.asyncio
async def test_read_message_returns_full_text(monkeypatch):
    """По id отдаётся ПОЛНЫЙ текст (не превью), text_truncated=false"""
    from app.mcp.tools import read_message as rm

    msg = _msg()
    _patch(monkeypatch, msg)
    res = await rm.read_message(str(msg.id))
    assert res["ok"] is True
    assert res["text"] == LONG_TEXT
    assert res["text_truncated"] is False


@pytest.mark.asyncio
async def test_read_message_invalid_and_missing(monkeypatch):
    """Мусорный id → ok:False без похода в БД; несуществующий → «не найдена»"""
    from app.mcp.tools import read_message as rm

    _patch(monkeypatch, None)
    assert (await rm.read_message("не-uuid"))["ok"] is False
    res = await rm.read_message(str(uuid.uuid4()))
    assert res["ok"] is False and "не найдена" in res["error"]
