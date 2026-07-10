"""MCP-сервер (HTTP / streamable-http) — тонкий вход. Реестр и тулы живут в ``app/mcp/``
(``app/mcp/tools/<имя>.py`` — по файлу на тул, авто-регистрация в общий реестр FastMCP).
Запуск: python mcp_main.py (compose-сервис ``mcp``). Эндпоинт: http://mcp:9000/mcp
"""
from __future__ import annotations

from app.mcp import mcp

# Ре-экспорт чистых хелперов для тестов (tests/test_mcp_media.py импортирует их отсюда).
from app.mcp.helpers import _channel_post_url, _media_path, _newest_image  # noqa: F401

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
