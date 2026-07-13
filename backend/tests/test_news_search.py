"""news_search: гибрид ilike + вектор по заголовкам. Вектор-попадания первыми, дедуп, отсев по
актуальному статусу из БД, фолбэк на ilike. Работает по новостям (search_messages) и постам
(search_posts — дедуп). Границы (БД/вектор) — фейки."""
import types
import uuid

from app.services import news_search


def _msg(status="pending"):
    return types.SimpleNamespace(id=uuid.uuid4(), status=status, title="t", text="x")


def _post(status="draft"):
    return types.SimpleNamespace(id=uuid.uuid4(), status=status, title="t")


# --- новости ---

def _patch_msgs(monkeypatch, *, ilike=None, by_ids=None):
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
    _patch_msgs(monkeypatch, ilike=hits)
    assert await news_search.search_messages(object(), query="qwe", statuses=["pending"], limit=5) == hits


async def test_vector_first_then_ilike_deduped(monkeypatch):
    v1, v2, shared = _msg(), _msg(), _msg()
    ilike_only = _msg()
    _patch_msgs(monkeypatch, ilike=[shared, ilike_only], by_ids=[v1, v2, shared])

    async def ranker(_q, _lim):
        return [(v1.id, 0.9), (v2.id, 0.8), (shared.id, 0.7)]

    res = await news_search.search_messages(
        object(), query="qwe", statuses=["pending"], limit=10, ranker=ranker
    )
    assert res == [v1, v2, shared, ilike_only]


async def test_vector_wrong_status_dropped(monkeypatch):
    posted = _msg(status="posted")  # вернул вектор, но ищем pending → отсеять
    ilike_hit = _msg()
    _patch_msgs(monkeypatch, ilike=[ilike_hit], by_ids=[posted])

    async def ranker(_q, _lim):
        return [(posted.id, 0.9)]

    res = await news_search.search_messages(
        object(), query="qwe", statuses=["pending"], limit=10, ranker=ranker
    )
    assert res == [ilike_hit]


async def test_ranker_error_falls_back_to_ilike(monkeypatch):
    ilike_hit = _msg()
    _patch_msgs(monkeypatch, ilike=[ilike_hit])

    async def broken(_q, _lim):
        raise RuntimeError("qdrant down")

    res = await news_search.search_messages(
        object(), query="qwe", statuses=["pending"], limit=10, ranker=broken
    )
    assert res == [ilike_hit]


# --- посты (дедуп) ---

async def test_search_posts_hybrid(monkeypatch):
    vp, ilike_post = _post(), _post(status="posted")

    async def fake_posts_ilike(_s, *, query, statuses, limit):
        return [ilike_post]

    async def fake_posts_by_ids(_s, ids):
        return {vp.id: vp}

    monkeypatch.setattr(news_search.posts_svc, "search_by_text", fake_posts_ilike)
    monkeypatch.setattr(news_search.posts_svc, "posts_by_ids", fake_posts_by_ids)

    async def ranker(_q, _lim):
        return [(vp.id, 0.95)]

    res = await news_search.search_posts(
        object(), query="тема", statuses=["draft", "posted"], limit=10, ranker=ranker
    )
    assert res == [vp, ilike_post]  # вектор-пост первым, затем ilike-only
