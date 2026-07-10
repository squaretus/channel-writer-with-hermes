"""Тесты планировщика пула listener'ов (pure)."""
from app.services.reconcile import plan_reconcile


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
