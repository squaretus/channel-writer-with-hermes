"""Индексатор _index_batch: pending → title-вектор, posted → чанки (+удаление старой title-точки при
переиндексе), пометка embedded_*. Границы (embed/Qdrant/сессия) — фейки, без сети."""
import types
import uuid

from app.tasks import indexing


class _Session:
    async def commit(self):
        return None


def _msg(status, embedded_status=None):
    return types.SimpleNamespace(
        id=uuid.uuid4(), status=status, title="Заголовок", text="Короткий текст новости.",
        embedded_status=embedded_status, embedded_at=None, embed_model=None,
    )


async def _embed(texts):
    return [[0.1, 0.2, 0.3] for _ in texts]


async def test_index_batch_pending_title_posted_chunks_and_reindex(monkeypatch):
    pending = _msg("pending")
    posted_fresh = _msg("posted")  # ещё не индексировался
    posted_reindex = _msg("posted", embedded_status="pending")  # был title → переиндекс чанками

    async def fake_list(_s, limit):
        return [pending, posted_fresh, posted_reindex]

    monkeypatch.setattr(indexing.messages_svc, "list_to_index", fake_list)

    ensured, upserts, deletes = [], [], []

    # сигнатура ЗЕРКАЛИТ production (`ensure_collection(name, *, dims)`) — иначе позиционный вызов
    # из _index_batch не отловился бы (баг P1a: keyword-only dims звали позиционно).
    async def ensure_collection(name, *, dims):
        ensured.append((name, dims))

    async def upsert(name, points):
        upserts.append((name, points))

    async def delete_by_message(name, mid):
        deletes.append((name, mid))

    res = await indexing._index_batch(
        _Session(), embed=_embed, provider_type="ollama", model="bge-m3",
        ensure_collection=ensure_collection, upsert=upsert, delete_by_message=delete_by_message,
    )

    assert res["messages_indexed"] == 1  # pending
    assert res["posted_reindexed"] == 2  # оба posted
    assert res["chunks"] == 3  # 3 новости × 1 чанк (текст короткий)
    assert res["dims"] == 3
    assert len(ensured) == 1 and ensured[0][1] == 3  # коллекция создана один раз, dim=3
    # старую title-точку удаляем ТОЛЬКО у переиндексируемого posted (был embedded_status='pending')
    assert [mid for _n, mid in deletes] == [posted_reindex.id]
    # все помечены проиндексированными под свой статус
    for m in (pending, posted_fresh, posted_reindex):
        assert m.embedded_at is not None
        assert m.embedded_status == m.status
        assert m.embed_model == "bge-m3"


async def test_index_batch_empty_backlog(monkeypatch):
    async def fake_list(_s, limit):
        return []

    monkeypatch.setattr(indexing.messages_svc, "list_to_index", fake_list)

    calls = []

    async def ensure_collection(name, *, dims):
        calls.append("ensure")

    res = await indexing._index_batch(
        _Session(), embed=_embed, provider_type="ollama", model="bge-m3",
        ensure_collection=ensure_collection, upsert=None, delete_by_message=None,
    )
    assert res["messages_indexed"] == 0 and res["chunks"] == 0
    assert calls == []  # ничего не создаём, если нечего индексировать
