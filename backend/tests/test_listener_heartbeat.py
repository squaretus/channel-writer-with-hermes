"""Эффективный статус аккаунта по heartbeat listener'а: сохранённый online/reconnecting без свежего
heartbeat показывается как offline (конец вечного `reconnecting` в UI при мёртвом listener'е)."""
from datetime import datetime, timedelta, timezone

from app.models.account import Account
from app.services.accounts import effective_account_status, listener_is_stale

NOW = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)


def _acc(status: str, hb):
    a = Account(label="x", bundle_dir="/b", account_ref="r", status=status)
    a.listener_heartbeat_at = hb
    a.last_error = None
    return a


def test_effective_status_marks_stale_listener_offline():
    acc = _acc("reconnecting", NOW - timedelta(seconds=61))
    eff = effective_account_status(acc, now=NOW)
    assert eff.status == "offline"
    assert "listener недоступен" in eff.last_error


def test_fresh_heartbeat_keeps_live_status():
    acc = _acc("online", NOW - timedelta(seconds=5))
    assert effective_account_status(acc, now=NOW).status == "online"


def test_offline_status_untouched_by_heartbeat():
    acc = _acc("offline", None)
    assert effective_account_status(acc, now=NOW).status == "offline"


def test_listener_is_stale_without_heartbeat():
    assert listener_is_stale(_acc("online", None), now=NOW) is True
    assert listener_is_stale(_acc("online", NOW - timedelta(seconds=10)), now=NOW) is False
