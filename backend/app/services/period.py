"""Разбор query-параметра period (по паттерну blik): пресет-строка или JSON-диапазон."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

_PRESETS = {
    "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "3h": 10800, "6h": 21600,
    "12h": 43200, "24h": 86400, "day": 86400, "7d": 604800, "30d": 2592000, "90d": 7776000,
}


def _parse_iso(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def resolve_period(period: str | None) -> tuple[datetime | None, datetime | None]:
    """period → (start, end). None → без ограничения.

    Пресет: ``1h``/``24h``/``7d``/… → окно ``now-Δ … now``.
    Диапазон: JSON ``["2026-01-01T..","2026-02-01T.."]``.
    Невалидное значение → ValueError (роутер отдаёт 422).
    """
    if not period:
        return None, None
    p = period.strip()
    if p.startswith("["):
        arr = json.loads(p)
        if not isinstance(arr, list) or len(arr) != 2:
            raise ValueError("range period must be [startISO, endISO]")
        start, end = _parse_iso(arr[0]), _parse_iso(arr[1])
        if end <= start:
            raise ValueError("end must be after start")
        return start, end
    secs = _PRESETS.get(p)
    if secs is None:
        raise ValueError(f"unknown period preset: {p}")
    now = datetime.now(timezone.utc)
    return now - timedelta(seconds=secs), now
