"""Тесты разбора query-параметра period (пресет | JSON-диапазон)."""
from datetime import timezone

import pytest

from app.services.period import resolve_period


def test_none_period_returns_no_bounds():
    """Пустой period → без ограничений"""
    assert resolve_period(None) == (None, None)
    assert resolve_period("") == (None, None)


def test_preset_period_gives_window():
    """Пресет 1h → окно шириной ~3600с, заканчивающееся сейчас"""
    start, end = resolve_period("1h")
    assert start is not None and end is not None
    assert abs((end - start).total_seconds() - 3600) < 2, "ширина окна ~1 час"


def test_range_period_parses_iso():
    """JSON-диапазон парсится, Z→UTC"""
    start, end = resolve_period('["2026-01-01T00:00:00Z","2026-01-02T00:00:00Z"]')
    assert start.tzinfo == timezone.utc
    assert (end - start).total_seconds() == 86400


def test_range_end_before_start_raises():
    """end раньше start → ошибка (роутер вернёт 422)"""
    with pytest.raises(ValueError):
        resolve_period('["2026-02-01T00:00:00Z","2026-01-01T00:00:00Z"]')


def test_unknown_preset_raises():
    """Неизвестный пресет → ошибка"""
    with pytest.raises(ValueError):
        resolve_period("42y")
