"""news_search: гибрид ilike + вектор. Вектор-попадания первыми, дедуп, отсев по актуальному статусу
из БД, фолбэк на ilike при отсутствии ranker'а. Границы (БД/вектор) — фейки."""
import types
import uuid

from app.services import news_search


def _msg(status="pending"):
    return types.SimpleNamespace(id=uuid.uuid4(), status=status, title="t", text="x")


def _patch(monkeypatch, *, ilike=None, by_ids=None):
    async def fake_search_by_text(_s, *, query, statuses, limit):
        return list(ilike or [])

    async def fake_by_ids(_s, ids):
        return {m.id: m for m in (by_ids or [])}

    monkeypatch.setattr(news_search.messages_svc, "search_by_text", fake_search_by_text)
    monkeypatch.setattr(news_search.messages_svc, "get_messages_by_ids", fake_by_ids)


async def test_empty_query_returns_empty():
    assert await news_search.search_messages(object(), query="  ", statuses=["pending"], limit=5) == []


async def test_ilike_only_when_no_ranker(monkeypatch):
    hits = [_msg(), _msg()]
    _patch(monkeypatch, ilike=hits)
    res = await news_search.search_messages(object(), query="qwe", statuses=["pending"], limit=5)
    assert res == hits


async def test_vector_hits_first_then_ilike_deduped(monkeypatch):
    v1, v2, shared = _msg(), _msg(), _msg()
    # ilike возвращает shared (уже в вектор-выдаче) + новый ilike-only
    ilike_only = _msg()
    _patch(monkeypatch, ilike=[shared, ilike_only], by_ids=[v1, v2, shared])

    async def ranker(_q, _st, _lim):
        return [(v1.id, 0.9), (v2.id, 0.8), (shared.id, 0.7)]

    res = await news_search.search_messages(
        object(), query="qwe", statuses=["pending"], limit=10, ranker=ranker
    )
    # порядок: вектор (v1,v2,shared) затем ilike-only; shared не дублируется
    assert res == [v1, v2, shared, ilike_only]


async def test_vector_hit_with_wrong_status_is_dropped(monkeypatch):
    posted = _msg(status="posted")  # вернул вектор, но ищем pending → отсеять
    ilike_hit = _msg()
    _patch(monkeypatch, ilike=[ilike_hit], by_ids=[posted])

    async def ranker(_q, _st, _lim):
        return [(posted.id, 0.9)]

    res = await news_search.search_messages(
        object(), query="qwe", statuses=["pending"], limit=10, ranker=ranker
    )
    assert res == [ilike_hit]


async def test_ranker_error_falls_back_to_ilike(monkeypatch):
    ilike_hit = _msg()
    _patch(monkeypatch, ilike=[ilike_hit])

    async def broken_ranker(_q, _st, _lim):
        raise RuntimeError("qdrant down")

    res = await news_search.search_messages(
        object(), query="qwe", statuses=["pending"], limit=10, ranker=broken_ranker
    )
    assert res == [ilike_hit]
