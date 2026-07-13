"""Тесты RSS-поллера: батч-коммит (один commit на ленту) и дедуп. Моки на границах — сеть
(httpx/feedparser/assert_public_url) и БД (SessionLocal/save_message)."""
import types
import uuid

from app import rss_poller


class _Resp:
    content = b"<rss/>"

    def raise_for_status(self):
        return None


class _Client:
    async def get(self, url, timeout=None, follow_redirects=False):
        return _Resp()


class _Session:
    """Фейк границы БД: считаем коммиты."""

    def __init__(self):
        self.commits = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def commit(self):
        self.commits += 1


async def _noop(*_a, **_k):
    return None


async def test_poll_feed_commits_once_per_feed_and_counts_new(monkeypatch):
    """Три записи (одна — дубль) → ровно ОДИН commit на ленту, save_message зовётся с commit=False,
    added считает только новые."""
    session = _Session()
    save_calls: list = []
    # parse_entry отдаёт по одной записи из очереди; 'dup' → save_message вернёт None (дубль).
    entries_fields = [({"hash": "a"}, None), ({"hash": "dup"}, None), ({"hash": "b"}, None)]

    monkeypatch.setattr(rss_poller, "assert_public_url_async", _noop)
    monkeypatch.setattr(rss_poller, "SessionLocal", lambda: session)
    monkeypatch.setattr(
        rss_poller.feedparser, "parse",
        lambda _content: types.SimpleNamespace(entries=[{}, {}, {}], feed={"title": "Лента"}),
    )
    monkeypatch.setattr(
        rss_poller.rss, "parse_entry",
        lambda _e, *, feed_title, host, now: entries_fields.pop(0),
    )

    async def fake_save(_s, _acc, fields, *, commit=True):
        save_calls.append(commit)
        return None if fields["hash"] == "dup" else uuid.uuid4()

    monkeypatch.setattr(rss_poller.messages_svc, "save_message", fake_save)

    feed = types.SimpleNamespace(id=uuid.uuid4(), url="https://ex.com/feed", title="Лента")
    added = await rss_poller.poll_feed(_Client(), feed)

    assert added == 2  # дубль не считаем
    assert session.commits == 1  # один commit на ленту (не на запись)
    assert save_calls == [False, False, False]  # запись в батче, без промежуточных коммитов
