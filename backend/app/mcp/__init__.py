"""MCP-слой: один процесс загружает ровно один capability-профиль."""
from __future__ import annotations

from app.mcp.profiles import tool_modules
from app.mcp.registry import MCP_PROFILE, mcp
from app.mcp.tools import load_tool_modules

_loaded = False


def load_profile() -> None:
    global _loaded
    if not _loaded:
        load_tool_modules(tool_modules(MCP_PROFILE))
        _loaded = True

__all__ = ["mcp", "MCP_PROFILE", "load_profile"]
