"""Индексатор _index_batch: векторизует новости (заголовок) и посты (заголовок+саммари — под дедуп
событий), у которых нет индекса под текущий ключ; помечает indexed_by += key; всегда delete_by_object
перед upsert. Границы — фейки."""
import types
import uuid

from app.tasks import indexing

KEY = "openrouter:bge-m3"


class _Session:
    async def commit(self):
        return None


def _msg(title="Заголовок новости", indexed_by=None):
    return types.SimpleNamespace(id=uuid.uuid4(), status="pending", title=title, text="текст",
                                 indexed_by=indexed_by or [], embedded_at=None)


def _post(title="Заголовок поста", indexed_by=None):
    return types.SimpleNamespace(id=uuid.uuid4(), status="draft", title=title,
                                 indexed_by=indexed_by or [], embedded_at=None)


async def _embed(texts):
    return [[0.1, 0.2, 0.3] for _ in texts]


def _wire(monkeypatch, msgs, posts):
    async def fake_msgs(_s, key=None, limit=50):
        return msgs

    async def fake_posts(_s, key=None, limit=50):
        return posts

    monkeypatch.setattr(indexing.messages_svc, "list_to_index", fake_msgs)
    monkeypatch.setattr(indexing.posts_svc, "list_posts_to_index", fake_posts)


async def test_index_batch_indexes_messages_and_posts(monkeypatch):
    m1, p1 = _msg(), _post()
    _wire(monkeypatch, [m1], [p1])

    ensured, upserts, deletes = [], [], []

    async def ensure_collection(name, *, dims):
        ensured.append((name, dims))

    async def upsert(name, points):
        upserts.append((name, points))

    async def delete_by_object(name, obj_type, oid):
        deletes.append((obj_type, oid))

    res = await indexing._index_batch(
        _Session(), embed=_embed, provider_type="openrouter", model="bge-m3", key=KEY,
        ensure_collection=ensure_collection, upsert=upsert, delete_by_object=delete_by_object,
    )

    assert res["messages_indexed"] == 1 and res["posts_indexed"] == 1
    assert res["points"] == 2 and res["dims"] == 3
    assert len(ensured) == 1 and ensured[0][1] == 3
    assert {ot for ot, _ in deletes} == {"message", "post"}
    for obj in (m1, p1):
        assert KEY in obj.indexed_by
        assert obj.embedded_at is not None


async def test_index_batch_skips_when_nothing_to_index(monkeypatch):
    _wire(monkeypatch, [], [])

    called = []

    async def ensure_collection(name, *, dims):
        called.append("ensure")

    res = await indexing._index_batch(
        _Session(), embed=_embed, provider_type="openrouter", model="bge-m3", key=KEY,
        ensure_collection=ensure_collection, upsert=None, delete_by_object=None,
    )
    assert res["points"] == 0 and called == []


async def test_index_batch_skips_empty_titles(monkeypatch):
    """Записи без заголовка не эмбедятся (у постов title гарантирован clause'ом, у новостей — фолбэк text)."""
    _wire(monkeypatch, [_msg(title="")], [])

    m = _msg(title="")
    m.text = ""
    _wire(monkeypatch, [m], [])

    async def ensure_collection(name, *, dims):
        raise AssertionError("не должно вызываться — нет непустых заголовков")

    res = await indexing._index_batch(
        _Session(), embed=_embed, provider_type="openrouter", model="bge-m3", key=KEY,
        ensure_collection=ensure_collection, upsert=None, delete_by_object=None,
    )
    assert res["points"] == 0


async def test_post_is_indexed_by_title_and_summary(monkeypatch):
    """Event-дедуп сравнивает СУТЬ события, а не только заголовок: у поста в вектор идёт
    title + summary. По одному заголовку «Anthropic запустил...» и «Anthropic привлёк...» слишком
    близки, а суть события различает саммари."""
    p = _post(title="Anthropic запустил Claude for Teachers")
    p.summary = "Бесплатный доступ для школьных учителей, проверка через FERPA"
    _wire(monkeypatch, [], [p])

    embedded: list[str] = []

    async def embed(texts):
        embedded.extend(texts)
        return [[0.1, 0.2, 0.3] for _ in texts]

    async def noop(*_a, **_k):
        return None

    await indexing._index_batch(
        _Session(), embed=embed, provider_type="openrouter", model="bge-m3", key=KEY,
        ensure_collection=noop, upsert=noop, delete_by_object=noop,
    )
    assert len(embedded) == 1
    assert "Claude for Teachers" in embedded[0]
    assert "FERPA" in embedded[0]
