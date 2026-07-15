"""Ручной форс переподключения аккаунта: сервис request_reconnect/clear_reconnect_request
и эндпоинт POST /accounts/{id}/reconnect. БД не нужна — фейковая сессия (get/execute/commit/refresh)."""
import types
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from uuid6 import uuid7

from app.api.v1 import admin_accounts
from app.database import get_session
from app.services import accounts as accounts_svc


def _account_ns(**over):
    """Транзитный аккаунт со всеми полями AccountOut (для from_attributes-сериализации)."""
    base = dict(
        id=uuid7(), label="acc", account_ref="123", use_proxy=False, proxy_type="",
        status="online", last_error=None, tg_user_id=None, tg_username=None,
        reconnect_requested_at=None, listener_heartbeat_at=datetime.now(timezone.utc),
        added_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc),
    )
    base.update(over)
    return types.SimpleNamespace(**base)


class _FakeSession:
    """Фейк на границе БД: get → заданный аккаунт (или None), execute/commit/refresh — учёт."""

    def __init__(self, account):
        self.account = account
        self.committed = False
        self.executed: list = []

    async def get(self, _model, _id):
        return self.account

    async def execute(self, stmt):
        self.executed.append(stmt)

    async def commit(self):
        self.committed = True

    async def refresh(self, _obj):
        pass


# --- сервис ---

async def test_request_reconnect_missing_returns_none():
    """Нет аккаунта → None (эндпоинт превратит в 404)"""
    assert await accounts_svc.request_reconnect(_FakeSession(None), uuid7()) is None


async def test_request_reconnect_sets_flag_and_status():
    """Есть аккаунт → status=reconnecting, last_error сброшен, флаг проставлен, commit"""
    acc = _account_ns(status="error", last_error="boom")
    sess = _FakeSession(acc)
    out = await accounts_svc.request_reconnect(sess, acc.id)
    assert out is acc
    assert acc.status == "reconnecting"
    assert acc.last_error is None
    assert acc.reconnect_requested_at is not None
    assert sess.committed is True


async def test_clear_reconnect_request_executes_and_commits():
    """Снятие флага — update + commit"""
    sess = _FakeSession(_account_ns())
    await accounts_svc.clear_reconnect_request(sess, uuid7())
    assert sess.executed and sess.committed is True


# --- эндпоинт ---

def _client(account):
    app = FastAPI()
    app.include_router(admin_accounts.router)

    async def _fake_session():
        yield _FakeSession(account)

    app.dependency_overrides[get_session] = _fake_session
    return TestClient(app)


def test_reconnect_endpoint_unknown_404():
    r = _client(None).post(f"/admin/accounts/{uuid7()}/reconnect")
    assert r.status_code == 404


def test_reconnect_endpoint_marks_reconnecting():
    acc = _account_ns(status="error", last_error="boom")
    r = _client(acc).post(f"/admin/accounts/{acc.id}/reconnect")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "reconnecting"
    assert body["last_error"] is None


def test_reconnect_rejects_when_listener_is_stale():
    """Нет свежего heartbeat listener'а → 503: переподключать некому."""
    acc = _account_ns(status="reconnecting", listener_heartbeat_at=None)
    r = _client(acc).post(f"/admin/accounts/{acc.id}/reconnect")
    assert r.status_code == 503
    assert "listener" in r.json()["detail"]
