"""Тул get_draft: отдаёт черновик ПО id (форма как get_latest_draft). get_latest_draft остаётся
только-последним — на один тул не вешаем две задачи. Границы (БД) — фейки."""
import types
import uuid


class _CtxSession:
    def __init__(self, post=None):
        self._post = post

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, _model, _pid):
        return self._post


def _draft(status="draft"):
    return types.SimpleNamespace(id=uuid.uuid4(), status=status, text="текст черновика", media=[])


async def test_get_draft_by_id_returns_shape(monkeypatch):
    """Валидный id → та же форма, что get_latest_draft (draft_id/text/media_path/sources)"""
    from app.mcp.tools import get_draft as gd
    from app.services import posts as posts_svc

    d = _draft()
    monkeypatch.setattr(gd, "SessionLocal", lambda: _CtxSession(post=d))

    async def fake_source_ids(_s, _pid):
        return []

    monkeypatch.setattr(posts_svc, "post_source_ids", fake_source_ids)
    monkeypatch.setattr(posts_svc, "draft_media_path", lambda _d: None)

    res = await gd.get_draft(str(d.id))
    assert res["ok"] is True
    assert res["draft_id"] == str(d.id)
    assert res["text"] == "текст черновика"
    assert res["sources"] == [] and res["source_message_id"] is None


async def test_get_draft_bad_id_and_non_draft(monkeypatch):
    """Мусорный id → ошибка; пост в другом статусе (не draft) → не найден"""
    from app.mcp.tools import get_draft as gd

    monkeypatch.setattr(gd, "SessionLocal", lambda: _CtxSession(post=None))
    res = await gd.get_draft("не-uuid")
    assert res["ok"] is False and "неверный draft_id" in res["error"]

    monkeypatch.setattr(gd, "SessionLocal", lambda: _CtxSession(post=_draft(status="posted")))
    res2 = await gd.get_draft(str(uuid.uuid4()))
    assert res2["ok"] is False and "не найден" in res2["error"]
