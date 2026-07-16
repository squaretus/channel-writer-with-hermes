"""vector_store: детерминированное имя коллекции (на модель+dims), форма точки Qdrant и что поиск
идёт через актуальный API qdrant-client (`query_points`, а не удалённый `search`)."""
import types
import uuid

import pytest

from app.services import vector_store


def test_collection_name_is_deterministic_and_slugged():
    n1 = vector_store.collection_name("openai_compat", "text-embedding-3-small", 1536)
    n2 = vector_store.collection_name("openai_compat", "text-embedding-3-small", 1536)
    assert n1 == n2
    assert n1 == "news__openai_compat__text_embedding_3_small__1536"
    assert vector_store.collection_name("gemini", "gemini-embedding-001", 3072) != n1


def test_make_point_payload_shape():
    oid = uuid.uuid4()
    p = vector_store.make_point(obj_type="post", obj_id=oid, vector=[0.1, 0.2])
    assert p.payload["obj_type"] == "post"
    assert p.payload["obj_id"] == str(oid)
    assert p.vector == [0.1, 0.2]


class _FakeQdrant:
    """Фейк-клиент qdrant: только query_points (как в 1.14+). Если код позовёт удалённый `search` —
    AttributeError, тест упадёт (страховка от регресса P1b)."""
    def __init__(self):
        self.calls = []

    async def query_points(self, *, collection_name, query, limit, score_threshold,
                           query_filter, with_payload):
        self.calls.append({"collection": collection_name, "query": query, "limit": limit})
        pt = types.SimpleNamespace(id="p1", score=0.9, payload={"obj_type": "message", "obj_id": "m1"})
        return types.SimpleNamespace(points=[pt])


async def test_search_uses_query_points(monkeypatch):
    fake = _FakeQdrant()
    monkeypatch.setattr(vector_store, "get_client", lambda: fake)
    hits = await vector_store.search("news__x__1", [0.1, 0.2, 0.3], obj_type="message", limit=5)
    assert len(hits) == 1 and hits[0].payload["obj_id"] == "m1"
    assert fake.calls and fake.calls[0]["query"] == [0.1, 0.2, 0.3]


async def test_search_swallows_errors_to_empty(monkeypatch):
    class _Boom:
        async def query_points(self, **_):
            raise RuntimeError("qdrant down")

    monkeypatch.setattr(vector_store, "get_client", lambda: _Boom())
    assert await vector_store.search("c", [0.1], obj_type="post", limit=3) == []


async def test_search_strict_surfaces_outage_instead_of_pretending_nothing_matched(monkeypatch):
    """Для дедупа «Qdrant лежит» и «похожих постов нет» — РАЗНЫЕ ответы. Обычный поиск глотает сбой
    и уходит на ilike; strict пробрасывает его, иначе недоступность читалась бы как «дублей нет»."""

    class _Down:
        async def query_points(self, **_kw):
            raise RuntimeError("qdrant down")

    monkeypatch.setattr(vector_store, "get_client", lambda: _Down())
    assert await vector_store.search("c", [0.1], obj_type="post") == []
    with pytest.raises(RuntimeError):
        await vector_store.search("c", [0.1], obj_type="post", strict=True)
