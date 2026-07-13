"""Health-recovery listener'а (A1), backoff-ретрай упавших (A2) и надзор за фон-таской (A3).

Всё — на фейках, без сети: проверяем pure-хелперы reconcile, is_healthy на фейк-клиенте
и перезапуск Supervisor.
"""
import asyncio

import pytest

from app.services.reconcile import backoff_cycles, tick_failed
from app.supervisor import Supervisor
from app.telegram.listener import AccountListener


class _FakeClient:
    def __init__(self, connected: bool, authorized: bool):
        self._connected = connected
        self._authorized = authorized

    def is_connected(self):
        return self._connected

    async def is_user_authorized(self):
        return self._authorized


def _listener_with(client):
    lst = AccountListener.__new__(AccountListener)
    lst._client = client
    return lst


async def test_is_healthy_true_when_connected_and_authorized():
    lst = _listener_with(_FakeClient(True, True))
    assert await lst.is_healthy() is True


@pytest.mark.parametrize("connected,authorized", [(False, True), (True, False), (False, False)])
async def test_is_healthy_false_on_dead_connection(connected, authorized):
    lst = _listener_with(_FakeClient(connected, authorized))
    assert await lst.is_healthy() is False


async def test_is_healthy_false_on_error():
    class _Boom:
        def is_connected(self):
            raise RuntimeError("boom")

    assert await _listener_with(_Boom()).is_healthy() is False


def test_backoff_cycles_growth_and_cap():
    assert backoff_cycles(1) == 1
    assert backoff_cycles(2) == 2
    assert backoff_cycles(3) == 4
    assert backoff_cycles(100) == 30  # потолок


def test_tick_failed_decrements_and_releases_ready():
    failed = {"a": {"attempts": 1, "cooldown": 1}, "b": {"attempts": 2, "cooldown": 3}}
    ready = tick_failed(failed)
    assert ready == {"a"}  # cooldown 1→0 → готов к ретраю, ушёл из failed
    assert "a" not in failed
    assert failed["b"]["cooldown"] == 2  # ещё ждёт


async def test_supervisor_restarts_on_crash():
    calls = {"n": 0}

    async def factory():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        await asyncio.sleep(3600)

    sup = Supervisor(factory, "test")
    await asyncio.sleep(0.05)
    assert calls["n"] == 2
    assert sup.restarts == 1
    await sup.stop()


async def test_supervisor_stop_does_not_restart():
    async def factory():
        await asyncio.sleep(3600)

    sup = Supervisor(factory, "test")
    await asyncio.sleep(0.01)
    await sup.stop()
    assert sup.restarts == 0
