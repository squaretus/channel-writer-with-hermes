"""Тесты статусов сообщения: валидация, матрица ручных переходов, guard удаления.
БД не нужна — фейковая сессия (get/execute/delete/commit)."""
import types

import pytest
from uuid6 import uuid7

from app.services.messages import (
    MANUAL_TRANSITIONS,
    VALID_STATUSES,
    apply_manual_status,
    delete_message,
    set_message_status,
)


def _msg(status="pending"):
    return types.SimpleNamespace(id=uuid7(), status=status, media=[])


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class _FakeSession:
    """Фейк на границе БД: get → заданное сообщение, execute → «есть ли привязка к посту»."""

    def __init__(self, msg=None, linked=False):
        self.msg = msg
        self.linked = linked
        self.committed = False
        self.deleted = []

    async def get(self, _model, _mid):
        return self.msg

    async def execute(self, _q):
        return _FakeResult(("row",) if self.linked else None)

    async def delete(self, obj):
        self.deleted.append(obj)

    async def commit(self):
        self.committed = True


def test_valid_statuses_are_lifecycle():
    """Набор статусов = жизненный цикл новости: ожидает → использовано/отклонено; archived — архив для ретро"""
    assert set(VALID_STATUSES) == {"pending", "posted", "rejected", "archived"}


def test_manual_transitions_never_target_posted():
    """В posted вручную нельзя из НИКАКОГО статуса — его ставит только система (publish/approve)"""
    assert set(MANUAL_TRANSITIONS) == set(VALID_STATUSES)
    assert all("posted" not in targets for targets in MANUAL_TRANSITIONS.values())


async def test_set_status_rejects_invalid_before_db():
    """Недопустимый статус → ValueError ещё до обращения к сессии (session не используется)"""
    with pytest.raises(ValueError):
        await set_message_status(None, uuid7(), "bogus")


async def test_set_status_rejects_dead_analyzed():
    """'analyzed' выпилен (миграция 0011): попытка выставить его → ValueError до обращения к БД"""
    with pytest.raises(ValueError):
        await set_message_status(None, uuid7(), "analyzed")


async def test_system_setter_still_sets_posted():
    """Системный путь (publish/approve_draft) по-прежнему ставит posted без проверки переходов"""
    session = _FakeSession(msg=_msg("pending"))
    assert await set_message_status(session, uuid7(), "posted") is True
    assert session.msg.status == "posted" and session.committed


async def test_manual_all_allowed_transitions_pass():
    """Каждый разрешённый переход из матрицы проходит и коммитится"""
    for src, targets in MANUAL_TRANSITIONS.items():
        for dst in targets:
            session = _FakeSession(msg=_msg(src))
            msg = await apply_manual_status(session, uuid7(), dst)
            assert msg is not None and msg.status == dst and session.committed


async def test_manual_forbidden_transitions_raise():
    """Запрещённые ручные переходы (в т.ч. любой → posted) → ValueError, статус не меняется"""
    for src, dst in [("pending", "posted"), ("archived", "posted"), ("rejected", "posted")]:
        session = _FakeSession(msg=_msg(src))
        with pytest.raises(ValueError):
            await apply_manual_status(session, uuid7(), dst)
        assert session.msg.status == src and not session.committed


async def test_manual_same_status_is_noop():
    """Same-status — идемпотентный no-op: объект возвращается, commit не делается"""
    session = _FakeSession(msg=_msg("rejected"))
    msg = await apply_manual_status(session, uuid7(), "rejected")
    assert msg is session.msg and not session.committed


async def test_manual_invalid_status_before_db():
    """Мусорный статус → ValueError до обращения к сессии"""
    with pytest.raises(ValueError):
        await apply_manual_status(None, uuid7(), "bogus")


async def test_manual_not_found_returns_none():
    session = _FakeSession(msg=None)
    assert await apply_manual_status(session, uuid7(), "rejected") is None


async def test_delete_blocked_when_message_is_post_source():
    """Новость-источник поста удалить нельзя: ValueError, delete/commit не вызываются"""
    session = _FakeSession(msg=_msg("posted"), linked=True)
    with pytest.raises(ValueError):
        await delete_message(session, uuid7())
    assert session.deleted == [] and not session.committed


async def test_delete_passes_without_post_link():
    """Без привязки к посту — удаляется как раньше"""
    session = _FakeSession(msg=_msg("pending"), linked=False)
    assert await delete_message(session, uuid7()) is True
    assert session.deleted == [session.msg] and session.committed


class _ListSession:
    """Фейк для list_messages: возвращает пустую выборку, фиксирует факт запроса."""

    def __init__(self):
        self.executed = False

    async def execute(self, _q):
        self.executed = True
        return self

    def scalars(self):
        return self

    def all(self):
        return []


async def test_list_messages_validates_statuses_before_db():
    """Мусорный статус в серверном фильтре → ValueError до обращения к БД (роут отдаст 422)"""
    from app.services.messages import list_messages

    with pytest.raises(ValueError):
        await list_messages(None, status=["pending", "bogus"])


async def test_list_messages_accepts_multi_status_and_channels():
    """Мульти-фильтры (status список + channels) — валидные значения проходят до выборки"""
    from app.services.messages import list_messages

    session = _ListSession()
    rows = await list_messages(
        session, status=["pending", "rejected"], channels=["tg:x", "rss:hn"], limit=10
    )
    assert rows == [] and session.executed
