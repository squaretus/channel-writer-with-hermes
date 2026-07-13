"""MCP delete_draft: стирает последний черновик из БД (не reject!), статусы новостей не трогает."""
import uuid

import pytest


class _FakeSession:
    def __init__(self):
        self.deleted = []
        self.committed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def delete(self, obj):
        self.deleted.append(obj)

    async def commit(self):
        self.committed = True


class _FakeDraft:
    def __init__(self):
        self.id = uuid.uuid4()


def _patch(monkeypatch, draft):
    from app.mcp import registry
    from app.mcp.tools import delete_draft as dd
    from app.services import posts as posts_svc

    session = _FakeSession()

    async def fake_latest(_s):
        return draft

    async def fake_record(_name):
        return None

    monkeypatch.setattr(dd, "SessionLocal", lambda: session)
    monkeypatch.setattr(posts_svc, "latest_draft", fake_latest)
    monkeypatch.setattr(registry, "_record_usage", fake_record)
    return session


@pytest.mark.asyncio
async def test_delete_draft_removes_row(monkeypatch):
    """Черновик есть → строка удалена, commit, в ответе его draft_id"""
    from app.mcp.tools import delete_draft as dd

    draft = _FakeDraft()
    session = _patch(monkeypatch, draft)
    res = await dd.delete_draft()
    assert res == {"ok": True, "draft_id": str(draft.id)}
    assert session.deleted == [draft] and session.committed


@pytest.mark.asyncio
async def test_delete_draft_no_draft(monkeypatch):
    """Черновика нет → {ok: False}, ничего не удаляется"""
    from app.mcp.tools import delete_draft as dd

    session = _patch(monkeypatch, None)
    res = await dd.delete_draft()
    assert res["ok"] is False
    assert session.deleted == []
