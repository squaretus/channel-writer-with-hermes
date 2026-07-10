"""MCP get_pending: агент сам выбирает глубину выборки — limit (сколько) + offset (листать глубже).

Причина (09.07.2026): раньше был только limit — агент не мог дозапросить «следующую пачку»,
не перечитывая те же новости. Фильтр рекламы (is_ad) — настоящий, БД — фейк.
"""
from __future__ import annotations

import types
import uuid
from datetime import datetime, timezone

import pytest


def _msg(i: int):
    return types.SimpleNamespace(
        id=uuid.uuid4(), channel_title="Канал", channel_key="tg:ch", source_type="tg",
        title=f"Новость номер {i}", text=f"Обычный текст новости {i} без промо-маркеров.",
        url=f"https://example.com/{i}", media=[],
        received_at=datetime.now(timezone.utc), status="pending",
    )


class _FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _patch(monkeypatch, rows):
    from app.mcp import registry
    from app.mcp.tools import get_pending as m

    async def fake_list_pending(_session, limit):
        return rows[:limit]

    async def fake_count_pending(_session):
        return len(rows)

    async def fake_record(_name):
        return None

    monkeypatch.setattr(m, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(m.messages_svc, "list_pending", fake_list_pending)
    monkeypatch.setattr(m.messages_svc, "count_pending", fake_count_pending)
    monkeypatch.setattr(registry, "_record_usage", fake_record)
    return m


@pytest.mark.asyncio
async def test_get_pending_offset_pages_without_overlap(monkeypatch):
    """Страницы limit=3/offset=0 и offset=3 не пересекаются и идут подряд; за концом ленты — пусто"""
    rows = [_msg(i) for i in range(10)]
    m = _patch(monkeypatch, rows)

    page1 = await m.get_pending(limit=3)
    page2 = await m.get_pending(limit=3, offset=3)
    assert [d["title"] for d in page1["news"]] == ["Новость номер 0", "Новость номер 1", "Новость номер 2"]
    assert [d["title"] for d in page2["news"]] == ["Новость номер 3", "Новость номер 4", "Новость номер 5"]
    assert (await m.get_pending(limit=5, offset=100))["news"] == []


@pytest.mark.asyncio
async def test_get_pending_reports_total_and_has_more(monkeypatch):
    """Сигнал масштаба ленты: total_pending = вся лента, has_more=true пока окно её не исчерпало.
    Причина (09.07.2026): агент позвал с дефолтным limit=5 при 442 pending и решил
    «в ленте всего 5 новостей» — голый список не сообщал, что за окном есть ещё."""
    rows = [_msg(i) for i in range(10)]
    m = _patch(monkeypatch, rows)

    res = await m.get_pending(limit=3)
    assert res["showing"] == 3 and res["total_pending"] == 10 and res["has_more"] is True

    tail = await m.get_pending(limit=30, offset=0)
    assert tail["showing"] == 10 and tail["has_more"] is False


@pytest.mark.asyncio
async def test_get_pending_caps_limit_and_offset(monkeypatch):
    """Кап от раздувания контекста: limit режется до 30, отрицательные значения не ломают"""
    rows = [_msg(i) for i in range(100)]
    m = _patch(monkeypatch, rows)

    assert (await m.get_pending(limit=500))["showing"] == 30
    assert (await m.get_pending(limit=-5, offset=-7))["showing"] == 1  # минимум одна, offset с нуля
