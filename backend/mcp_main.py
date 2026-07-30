"""Локальный запуск MCP-сервера одной командой.

В compose используется ``uvicorn app.mcp.asgi:app`` — там нужен явный контроль над сервером и
health-эндпоинт. Этот файл остаётся для запуска руками во время отладки."""
from __future__ import annotations

if __name__ == "__main__":
    import uvicorn

    from app.mcp.asgi import app

    uvicorn.run(app, host="0.0.0.0", port=9000)
