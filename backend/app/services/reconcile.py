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


_MAX_BACKOFF_CYCLES = 30


def backoff_cycles(attempts: int) -> int:
    """Экспоненциальный backoff в циклах reconcile: 1,2,4,8,… с потолком _MAX_BACKOFF_CYCLES."""
    return min(_MAX_BACKOFF_CYCLES, 2 ** max(0, attempts - 1))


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
