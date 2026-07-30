"""ASGI-вход MCP-сервера: приложение FastMCP + собственный /healthz для compose-healthcheck.

Запускается явным uvicorn (как backend), а не через ``mcp.run()``: нужен контроль над сервером и
health-эндпоинт, по которому ``hermes-*`` ждут ``service_healthy`` вместо ``service_started``.

Проверка токена и загрузка профиля — на импорте модуля, чтобы контейнер падал сразу при плохом
конфиге, а не на первом запросе агента.
"""
from __future__ import annotations

import os

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.mcp import MCP_PROFILE, load_profile, mcp
from app.mcp.grants_runtime import install_list_filter
from app.mcp.registry import validate_server_token

from app.mcp.helpers import _channel_post_url, _media_path, _newest_image  # noqa: F401

if MCP_PROFILE == "admin-read":
    raise SystemExit("admin-read profile cannot run as an MCP server")

validate_server_token(os.getenv("MCP_BEARER_TOKEN", ""))
load_profile()
install_list_filter()


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_request: Request) -> JSONResponse:
    """Liveness для compose. Штатный ``custom_route`` FastMCP не требует Bearer — это ровно то,
    что нужно healthcheck'у, и именно так его назначение описано в самом FastMCP."""
    return JSONResponse({"ok": True, "profile": MCP_PROFILE})


app = mcp.streamable_http_app()
