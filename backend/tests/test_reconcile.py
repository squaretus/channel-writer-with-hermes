"""Тесты планировщика пула listener'ов (pure)."""
import types

from app.services.reconcile import (
    plan_reconcile,
    retry_cooldown_cycles,
    select_reconnect_requests,
)


def test_plan_reconcile_adds_new_accounts():
    """Аккаунт есть в БД, но не активен → в to_add"""
    to_add, to_remove = plan_reconcile(active_ids=set(), db_ids={"a", "b"})
    assert to_add == {"a", "b"} and to_remove == set()


def test_plan_reconcile_removes_gone_accounts():
    """Активен, но в БД пропал → в to_remove"""
    to_add, to_remove = plan_reconcile(active_ids={"a", "b"}, db_ids={"a"})
    assert to_add == set() and to_remove == {"b"}


def test_plan_reconcile_stable_when_matched():
    """Совпадают → ничего не трогаем"""
    to_add, to_remove = plan_reconcile(active_ids={"a"}, db_ids={"a"})
    assert to_add == set() and to_remove == set()


def test_retry_cooldown_cycles_30min():
    """30 мин при цикле 10с → 180 циклов"""
    assert retry_cooldown_cycles(1800.0, 10.0) == 180


def test_retry_cooldown_cycles_rounds():
    """Не кратный интервал округляется"""
    assert retry_cooldown_cycles(1800.0, 7.0) == 257  # round(257.14)


def test_retry_cooldown_cycles_floor_one():
    """Интервал ретрая меньше цикла → пол = 1 (не быстрее раза в цикл)"""
    assert retry_cooldown_cycles(5.0, 10.0) == 1


def test_select_reconnect_requests_picks_flagged():
    """Только аккаунты с непустым reconnect_requested_at попадают в форс"""
    accounts = [
        types.SimpleNamespace(id="a", reconnect_requested_at=None),
        types.SimpleNamespace(id="b", reconnect_requested_at="2026-07-14T00:00:00Z"),
        types.SimpleNamespace(id="c", reconnect_requested_at=None),
    ]
    assert select_reconnect_requests(accounts) == {"b"}


def test_select_reconnect_requests_empty_when_none():
    """Нет флагов → пустой сет"""
    accounts = [types.SimpleNamespace(id="a", reconnect_requested_at=None)]
    assert select_reconnect_requests(accounts) == set()
