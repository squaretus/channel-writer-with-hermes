"""Stale-draft guard: `публикуй` не может случайно опубликовать устаревший черновик.

Если указан старый draft_id, а есть более новый черновик — approve_draft возвращает latest_draft_id и
ничего не публикует; force=true публикует именно указанный. e2e — нужна БД."""
import pytest
from sqlalchemy import delete

from app.config import settings
from app.database import SessionLocal
from app.mcp import registry
from app.mcp.tools import approve_draft as approve_module
from app.mcp.tools.approve_draft import approve_draft
from app.models.post import Post
from app.services import posts as posts_svc
from app.telegram.bot import SentPost


async def _reset():
    async with SessionLocal() as s:
        await s.execute(delete(Post).where(Post.target == "@ch"))
        await s.commit()


async def _mk_draft(text):
    async with SessionLocal() as s:
        p = await posts_svc.create_post(s, text=text, target="@ch", status="draft")
        return p.id


def _setup(monkeypatch, sent):
    async def _noop(_n):
        return None

    async def fake_send(text, media):
        sent.append(text)
        return SentPost(main_id="7", photo_id=None)

    monkeypatch.setattr(registry, "_record_usage", _noop)
    monkeypatch.setattr(settings, "tg_bot_token", "t")
    monkeypatch.setattr(settings, "tg_target_channel", "@ch")
    monkeypatch.setattr(approve_module, "_send_to_channel", fake_send)


@pytest.mark.asyncio
async def test_approve_stale_draft_is_blocked(monkeypatch):
    sent: list = []
    _setup(monkeypatch, sent)
    await _reset()
    old = await _mk_draft("Старый черновик на одобрение")
    new = await _mk_draft("Новый черновик на одобрение")

    res = await approve_draft(str(old))
    assert res["ok"] is False
    assert res["latest_draft_id"] == str(new)
    assert res["next_action"] == "get_latest_or_confirm_force"
    assert sent == []


@pytest.mark.asyncio
async def test_approve_stale_with_force_publishes(monkeypatch):
    sent: list = []
    _setup(monkeypatch, sent)
    await _reset()
    old = await _mk_draft("Старый черновик на одобрение")
    await _mk_draft("Новый черновик на одобрение")

    res = await approve_draft(str(old), force=True)
    assert res["ok"] is True
    assert len(sent) == 1


@pytest.mark.asyncio
async def test_approve_latest_without_id_publishes(monkeypatch):
    sent: list = []
    _setup(monkeypatch, sent)
    await _reset()
    await _mk_draft("Единственный черновик на одобрение")

    res = await approve_draft()
    assert res["ok"] is True
    assert len(sent) == 1
