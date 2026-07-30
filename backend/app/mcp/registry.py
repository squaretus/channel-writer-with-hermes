"""Профильный реестр MCP-тулов (FastMCP) с обязательной Bearer-аутентификацией серверов.

Тулы регистрируются нашим декоратором ``@tool`` (обёртка над ``mcp.tool``): он проставляет категорию
и на КАЖДЫЙ вызов пишет ``last_used_at`` (для витрины «актуальность тула»). ``functools.wraps`` сохраняет
имя/сигнатуру/docstring → схема тула для Hermes не меняется."""
from __future__ import annotations

import functools
import os
import secrets
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings


class StaticTokenVerifier(TokenVerifier):
    """Проверка внутреннего machine-to-machine Bearer token без OAuth issuer."""

    def __init__(self, token: str, *, client_id: str = "hermes") -> None:
        self._token = token
        self._client_id = client_id

    async def verify_token(self, token: str) -> AccessToken | None:
        if not secrets.compare_digest(token, self._token):
            return None
        return AccessToken(token=token, client_id=self._client_id, scopes=["mcp"])


def validate_server_token(token: str) -> str:
    if len(token) < 20:
        raise ValueError("MCP_BEARER_TOKEN must contain at least 20 characters")
    if token.upper().startswith("CHANGE_ME"):
        raise ValueError("MCP_BEARER_TOKEN must not be a placeholder")
    return token


def create_registry(profile: str, token: str = "") -> FastMCP:
    kwargs: dict[str, Any] = {}
    if token:
        issuer = os.getenv("MCP_AUTH_ISSUER_URL", f"http://mcp-{profile}:9000")
        resource = os.getenv("MCP_RESOURCE_URL", issuer)
        kwargs = {
            "token_verifier": StaticTokenVerifier(token, client_id=f"hermes-{profile}"),
            "auth": AuthSettings(
                issuer_url=issuer,
                resource_server_url=resource,
                required_scopes=["mcp"],
            ),
        }
    return FastMCP(
        f"tgchan-{profile}",
        host="0.0.0.0",
        port=9000,
        stateless_http=True,
        json_response=True,
        **kwargs,
    )


MCP_PROFILE = os.getenv("MCP_PROFILE", "admin-read")
mcp = create_registry(MCP_PROFILE, os.getenv("MCP_BEARER_TOKEN", ""))


async def _record_usage(name: str) -> None:
    """Отметить факт вызова тула (last_used_at=now, upsert по имени). Ошибки записи ГЛУШИМ —
    учёт использования не должен ронять сам тул."""
    try:
        from datetime import datetime, timezone

        from sqlalchemy.dialects.postgresql import insert

        from app.database import SessionLocal
        from app.models.mcp_tool_usage import McpToolUsage

        now = datetime.now(timezone.utc)
        stmt = (
            insert(McpToolUsage)
            .values(name=name, last_used_at=now)
            .on_conflict_do_update(index_elements=["name"], set_={"last_used_at": now})
        )
        async with SessionLocal() as session:
            await session.execute(stmt)
            await session.commit()
    except Exception:  # noqa: BLE001
        pass


def tool(*, category: str, **kwargs: Any) -> Callable:
    """Зарегистрировать MCP-тул с категорией и учётом использования. Применять вместо ``@mcp.tool``.

    Категория кладётся в ``meta`` FastMCP (``FastMCP.tool(meta=...)``); витрина
    ``api/v1/admin_mcp.py`` читает её обратно из ``Tool.meta``."""

    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kw: Any):
            from app.mcp.grants_runtime import is_disabled

            # Настоящая граница выключателя: Hermes кэширует tools/list и может позвать тул,
            # которого уже нет в списке. Проверяем ДО учёта, чтобы отказ не считался вызовом.
            reason = await is_disabled(MCP_PROFILE, fn.__name__)
            if reason is not None:
                return {
                    "ok": False,
                    "error": "инструмент выключен владельцем"
                    + (f": {reason}" if reason else ""),
                }
            await _record_usage(fn.__name__)
            return await fn(*args, **kw)

        meta = {"category": category, **kwargs.pop("meta", {})}
        return mcp.tool(meta=meta, **kwargs)(wrapper)

    return deco
