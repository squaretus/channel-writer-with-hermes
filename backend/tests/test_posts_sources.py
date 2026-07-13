"""Источники поста has_many: create_post пишет post_sources (порядок + дедуп),
_parse_source_ids мерджит легаси-аргумент со списком."""
import uuid

from app.mcp.helpers import _parse_source_ids
from app.models.post import Post
from app.models.post_source import PostSource
from app.services.posts import create_post


class _FakeSession:
    """Фейк границы БД: собирает session.add, commit/refresh — no-op."""

    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    async def get(self, _model, _id):
        return None  # заголовок источника недоступен в фейке → title из summary-фолбэка

    async def commit(self):
        pass

    async def refresh(self, obj):
        pass


async def test_create_post_writes_sources_in_order_with_dedup():
    """message_ids=[a, b, a] → Post + ровно два PostSource в порядке [a, b], привязанные к посту"""
    a, b = uuid.uuid4(), uuid.uuid4()
    session = _FakeSession()
    post = await create_post(session, text="т", target="@ch", message_ids=[a, b, a])
    assert isinstance(session.added[0], Post)
    links = [x for x in session.added[1:] if isinstance(x, PostSource)]
    assert [ps.message_id for ps in links] == [a, b]
    assert all(ps.post_id == post.id for ps in links)


async def test_create_post_without_sources():
    """Свободный пост (без источников) → только Post, ни одного PostSource"""
    session = _FakeSession()
    await create_post(session, text="т", target="@ch")
    assert len(session.added) == 1 and isinstance(session.added[0], Post)


def test_parse_source_ids_merges_single_first_dedups_and_skips_garbage():
    """Одиночный id ПЕРВЫМ, дубли из списка отброшены, невалидный UUID молча пропущен"""
    a, b = uuid.uuid4(), uuid.uuid4()
    assert _parse_source_ids(str(a), [str(b), str(a), "мусор"]) == [a, b]
    assert _parse_source_ids(None, None) == []
    assert _parse_source_ids(None, [str(b)]) == [b]
    assert _parse_source_ids("не-uuid", None) == []
