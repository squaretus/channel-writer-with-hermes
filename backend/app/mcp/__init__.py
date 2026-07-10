"""MCP-слой: единый реестр FastMCP + авто-регистрируемые тулы. Импорт ``app.mcp`` поднимает реестр
и подтягивает все тулы (через ``tools`` авто-дискавери). И ``mcp_main.py`` (сервер), и админ-API
витрины импортируют отсюда ``mcp``."""
from __future__ import annotations

from app.mcp.registry import mcp
from app.mcp import tools as _tools  # noqa: F401  импорт триггерит авто-регистрацию тулов

__all__ = ["mcp"]
