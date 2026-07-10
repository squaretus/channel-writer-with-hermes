"""MCP get_posted: использованные новости + ссылка на НАШ пост (post_url из target/external_id)."""
import types
import uuid
from datetime import datetime, timezone

import pytest


class _FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _msg(title="Новость"):
    return types.SimpleNamespace(
        id=uuid.uuid4(), channel_title="Канал", channel_key="tg:ch", source_type="tg",
        title=title, text="текст", url="https://example.com/a", media=[],
        received_at=datetime.now(timezone.utc), status="posted",
    )


def _post(target="@mych", external_id="7", summary="Про X", topics=("x", "y")):
    return types.SimpleNamespace(
        id=uuid.uuid4(), target=target, external_id=external_id,
        summary=summary, topics=list(topics),
    )


def _patch(monkeypatch, msgs, pmap):
    from app.mcp import registry
    from app.mcp.tools import get_posted as gp

    async def fake_list(_s, limit=10):
        return msgs

    async def fake_pmap(_s, _ids):
        return pmap

    async def fake_record(_name):
        return None

    monkeypatch.setattr(gp, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(gp.messages_svc, "list_posted", fake_list)
    monkeypatch.setattr(gp.posts_svc, "posts_by_message_ids", fake_pmap)
    monkeypatch.setattr(registry, "_record_usage", fake_record)


@pytest.mark.asyncio
async def test_get_posted_returns_post_url(monkeypatch):
    """У новости есть пост с external_id → post_url = настоящая ссылка t.me на НАШ пост"""
    from app.mcp.tools import get_posted as gp

    m, p = _msg(), _post(target="@mych", external_id="7", summary="Про X", topics=("openai",))
    _patch(monkeypatch, [m], {m.id: p})
    out = await gp.get_posted()
    assert out[0]["post_id"] == str(p.id)
    assert out[0]["post_url"] == "https://t.me/mych/7"
    assert out[0]["status"] == "posted"
    assert out[0]["summary"] == "Про X" and out[0]["topics"] == ["openai"]


@pytest.mark.asyncio
async def test_get_posted_post_without_external_id(monkeypatch):
    """Пост без external_id (не зафиксирован в канале) → post_url=None, но post_id есть"""
    from app.mcp.tools import get_posted as gp

    m, p = _msg(), _post(external_id=None)
    _patch(monkeypatch, [m], {m.id: p})
    out = await gp.get_posted()
    assert out[0]["post_id"] == str(p.id) and out[0]["post_url"] is None


@pytest.mark.asyncio
async def test_get_posted_message_without_post(monkeypatch):
    """Новость posted, но пост не найден (данные разошлись) → оба поля None, тул не падает"""
    from app.mcp.tools import get_posted as gp

    _patch(monkeypatch, [_msg()], {})
    out = await gp.get_posted()
    assert out[0]["post_id"] is None and out[0]["post_url"] is None
