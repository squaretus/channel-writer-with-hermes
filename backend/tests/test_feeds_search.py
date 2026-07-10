"""Серверный поиск источников (?q=): ilike по url И названию; без q — фильтра нет."""
from app.services.feeds import list_feeds


class _CaptureSession:
    """Фейк границы БД: перехватывает построенный select."""

    def __init__(self):
        self.stmt = None

    async def execute(self, stmt):
        self.stmt = stmt

        class _R:
            def scalars(self):
                return []

        return _R()


async def test_search_filters_by_url_and_title_ilike():
    """q задан → в SQL есть регистронезависимый LIKE и по url, и по title"""
    session = _CaptureSession()
    await list_feeds(session, q="Hacker")
    sql = str(session.stmt)
    assert "LIKE" in sql
    assert "feeds.url" in sql and "feeds.title" in sql
    assert "lower" in sql  # icontains = ILIKE-семантика через lower()


async def test_no_query_no_filter():
    """q=None/пустой → WHERE-фильтра нет (полный список)"""
    session = _CaptureSession()
    await list_feeds(session, q=None)
    assert "LIKE" not in str(session.stmt)
    await list_feeds(session, q="   ")
    assert "LIKE" not in str(session.stmt)
