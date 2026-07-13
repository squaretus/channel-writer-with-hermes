"""Планирование пула listener'ов: какие аккаунты поднять, какие погасить. Pure."""
from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar

T = TypeVar("T")


def plan_reconcile(active_ids: Iterable[T], db_ids: Iterable[T]) -> tuple[set[T], set[T]]:
    """(активные сейчас, желаемые из БД) → (поднять, погасить)."""
    active = set(active_ids)
    wanted = set(db_ids)
    return wanted - active, active - wanted


def retry_cooldown_cycles(retry_interval: float, reconcile_interval: float) -> int:
    """Плоский cooldown упавшего аккаунта в циклах reconcile (пробуем строго раз в retry_interval).

    reconcile_interval — период цикла (сек), retry_interval — как редко пробовать (сек). Пол = 1
    цикл (не быстрее, чем раз в цикл), чтобы деление на маленький интервал не давало 0.
    """
    return max(1, round(retry_interval / reconcile_interval))


def select_reconnect_requests(accounts: Iterable) -> set:
    """id аккаунтов с непустым reconnect_requested_at — ручной форс переподключения."""
    return {a.id for a in accounts if getattr(a, "reconnect_requested_at", None) is not None}


def tick_failed(failed: dict[T, dict]) -> set[T]:
    """Декремент cooldown у всех упавших аккаунтов; вернуть готовых к повторной попытке
    (cooldown достиг 0) и убрать их из failed (мутирует). Готовые снова попадут в to_add."""
    ready: set[T] = set()
    for k, st in list(failed.items()):
        st["cooldown"] -= 1
        if st["cooldown"] <= 0:
            ready.add(k)
            del failed[k]
    return ready
