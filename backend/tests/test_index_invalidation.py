"""SQL-ветки инвалидации/бэкфилла индекса (закрывают edge-кейсы прошлого ревью): очистка ключа
коллекции из indexed_by при смене dims/extra_params и бэкфилл title старым постам. Реальной БД нет —
захватываем построенный statement фейк-сессией и проверяем скомпилированный SQL (стиль проекта: фейки)."""
import types

from sqlalchemy.dialects import postgresql

from app.services import llm_providers
from app.services import posts as posts_svc


class _RecSession:
    """Фейк границы БД: копит execute(stmt), commit — счётчик; execute возвращает rowcount."""
    def __init__(self, rowcount: int = 3):
        self.executed: list = []
        self.commits = 0
        self._rowcount = rowcount

    async def execute(self, stmt):
        self.executed.append(stmt)
        return types.SimpleNamespace(rowcount=self._rowcount)

    async def commit(self):
        self.commits += 1


def _compiled(stmt):
    c = stmt.compile(dialect=postgresql.dialect())
    return str(c).lower(), str(list(c.params.values()))


async def test_clear_index_key_updates_messages_and_posts():
    """Очистка ключа → по одному UPDATE на messages и posts: фильтр indexed_by @> [key], удаление
    элемента indexed_by - key; ключ присутствует в параметрах."""
    s = _RecSession()
    await llm_providers._clear_index_key(s, "openrouter:bge-m3")

    assert len(s.executed) == 2 and s.commits == 1
    tables = " ".join(_compiled(x)[0] for x in s.executed)
    assert "update messages" in tables and "update posts" in tables
    for stmt in s.executed:
        sql, params = _compiled(stmt)
        assert "@>" in sql  # where indexed_by @> [key]
        assert "indexed_by -" in sql  # values indexed_by = indexed_by - key (удаление элемента)
        assert "openrouter:bge-m3" in params


async def test_backfill_titles_coalesces_source_summary_text():
    """Бэкфилл: UPDATE posts с COALESCE(источник-заголовок, summary, left(text,300)) для title IS NULL;
    возвращает rowcount."""
    s = _RecSession(rowcount=37)
    n = await posts_svc.backfill_titles(s)

    assert n == 37 and s.commits == 1 and len(s.executed) == 1
    sql, _ = _compiled(s.executed[0])
    assert "update posts" in sql
    assert "coalesce" in sql  # источник → summary → обрезка
    assert "title is null" in sql  # только посты без заголовка
    assert "left(" in sql  # фолбэк-обрезка текста
