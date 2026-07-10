"""MCP групповые операции над новостями: set_status списком + delete_messages.

Причина (09.07.2026): агент отклонял новости по одной — 4 вызова тула вместо одного,
лишние ходы и токены. Статус/удаление принимают СПИСОК id, результат — по каждой.
Границы (БД/registry) — фейки; правила переходов НЕ мокаем (это наш же сервис — «мок только
на границах»), поэтому фейк-сессия отдаёт SimpleNamespace-новости настоящему apply_manual_status.
"""
from __future__ import annotations

import types
import uuid

import pytest


def _msg(status="pending"):
    return types.SimpleNamespace(id=uuid.uuid4(), status=status, media=[])


class _FakeSession:
    """session.get(Message, id) по словарю; commit — no-op; delete помечает."""

    def __init__(self, by_id: dict):
        self.by_id = by_id
        self.deleted: list = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, _model, mid):
        return self.by_id.get(mid)

    async def commit(self):
        return None

    async def delete(self, obj):
        self.deleted.append(obj)

    async def execute(self, _q):  # guard-запрос post_sources в delete_message → «не привязана»
        class _Res:
            def first(self):
                return None

        return _Res()


def _patch(monkeypatch, module, session):
    from app.mcp import registry

    async def fake_record(_name):
        return None

    monkeypatch.setattr(module, "SessionLocal", lambda: session)
    monkeypatch.setattr(registry, "_record_usage", fake_record)


@pytest.mark.asyncio
async def test_set_status_bulk_updates_list(monkeypatch):
    """Список message_ids отклоняется ОДНИМ вызовом; дубли в списке не считаются дважды"""
    from app.mcp.tools import set_status as m

    msgs = [_msg(), _msg(), _msg()]
    _patch(monkeypatch, m, _FakeSession({x.id: x for x in msgs}))
    ids = [str(x.id) for x in msgs]
    res = await m.set_status("rejected", message_ids=[*ids, ids[0]])
    assert res == {"ok": True, "updated": 3, "errors": []}
    assert all(x.status == "rejected" for x in msgs)


@pytest.mark.asyncio
async def test_set_status_partial_errors_are_per_id(monkeypatch):
    """Смешанный список: мусорный id, не найденная и запрещённый переход НЕ валят остальные —
    валидные обновлены, по каждой проблеме своя ошибка"""
    from app.mcp.tools import set_status as m

    good = _msg()
    posted = _msg(status="posted")  # posted → archived запрещён (можно только в pending)
    _patch(monkeypatch, m, _FakeSession({good.id: good, posted.id: posted}))
    res = await m.set_status(
        "archived", message_ids=["не-uuid", str(uuid.uuid4()), str(posted.id), str(good.id)]
    )
    assert res["ok"] is False and res["updated"] == 1
    assert good.status == "archived" and posted.status == "posted"
    assert len(res["errors"]) == 3
    assert any("неверный message_id" in e for e in res["errors"])
    assert any("не найдена" in e for e in res["errors"])
    assert any("запрещён" in e for e in res["errors"])


@pytest.mark.asyncio
async def test_set_status_legacy_single_and_empty(monkeypatch):
    """Одиночный message_id работает как раньше; пустой вызов и мусорный статус — честная ошибка
    БЕЗ похода в БД"""
    from app.mcp.tools import set_status as m

    msg = _msg()
    _patch(monkeypatch, m, _FakeSession({msg.id: msg}))
    assert (await m.set_status("rejected", message_id=str(msg.id)))["ok"] is True
    assert msg.status == "rejected"

    _patch(monkeypatch, m, _FakeSession({}))
    assert (await m.set_status("rejected"))["ok"] is False
    bad = await m.set_status("мусор", message_id=str(msg.id))
    assert bad["ok"] is False and "недопустимый статус" in bad["errors"][0]


@pytest.mark.asyncio
async def test_delete_messages_bulk_and_errors(monkeypatch):
    """Групповое удаление: валидные удалены, мусорный/не найденный id — ошибки по каждой"""
    from app.mcp.tools import delete_messages as m

    msgs = [_msg(), _msg()]
    session = _FakeSession({x.id: x for x in msgs})
    _patch(monkeypatch, m, session)
    res = await m.delete_messages([str(msgs[0].id), "не-uuid", str(uuid.uuid4()), str(msgs[1].id)])
    assert res["ok"] is False and res["deleted"] == 2
    assert len(session.deleted) == 2
    assert len(res["errors"]) == 2

    assert (await m.delete_messages([]))["ok"] is False


@pytest.mark.asyncio
async def test_delete_messages_guard_post_source(monkeypatch):
    """Новость-источник поста НЕ удаляется: guard из delete_message отдаётся ошибкой по id"""
    from app.mcp.tools import delete_messages as m

    msg = _msg()

    class _LinkedSession(_FakeSession):
        async def execute(self, _q):  # guard-запрос находит привязку post_sources
            class _Res:
                def first(self):
                    return (uuid.uuid4(),)

            return _Res()

    session = _LinkedSession({msg.id: msg})
    _patch(monkeypatch, m, session)
    res = await m.delete_messages([str(msg.id)])
    assert res["ok"] is False and res["deleted"] == 0
    assert "источник поста" in res["errors"][0]
    assert session.deleted == []
