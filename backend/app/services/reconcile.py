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
