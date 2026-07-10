"""Витрина MCP: исходник тула по конвенции «имя тула == файл app/mcp/tools/<имя>.py»."""
from app.api.v1.admin_mcp import _tool_source


def test_tool_source_reads_tool_file():
    """Для реального тула отдаётся содержимое его файла (видна сигнатура функции)"""
    src = _tool_source("get_pending")
    assert "async def get_pending" in src
    assert "@tool(" in src  # файл целиком, с декоратором регистрации


def test_tool_source_missing_tool_is_empty():
    """Несуществующий тул → "" (витрина не падает, страница просто не показывает код)"""
    assert _tool_source("no_such_tool") == ""


class _EmptyUsageSession:
    """Фейк сессии: select(McpToolUsage) → пусто (last_used_at нас тут не интересует)."""

    async def execute(self, _q):
        return self

    def scalars(self):
        return []


async def test_route_descriptions_are_cleandoced():
    """Описания тулов в выдаче роута — через inspect.cleandoc НА СЕРВЕРЕ: идемпотентны к повторному
    cleandoc (раньше фронт воспроизводил его сам — дубль питоновской логики)"""
    import inspect

    from app.api.v1.admin_mcp import list_mcp_tools

    tools = await list_mcp_tools(_EmptyUsageSession())
    multiline = [t.description for t in tools if "\n" in t.description]
    assert multiline, "ожидались многострочные docstring'и тулов"
    for d in multiline:
        assert inspect.cleandoc(d) == d  # уже чистые: повторный cleandoc ничего не меняет
