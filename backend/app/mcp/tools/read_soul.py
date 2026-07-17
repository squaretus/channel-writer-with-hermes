from __future__ import annotations

from app.config import HermesInstance, settings
from app.mcp.registry import tool
from app.services import soul as soul_svc


@tool(category="Персона")
async def read_soul(instance: HermesInstance | None = None) -> dict:
    """Прочитай SOUL.md. Personal может указать personal/editorial; editorial видит только свой.
    Используй перед edit_soul. Возвращает content + char_count + cap."""
    try:
        target = soul_svc.resolve_tool_instance(settings.mcp_hermes_instance, instance)
    except soul_svc.SoulError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "instance": target, **await soul_svc.read_soul(
        settings.hermes_paths(target).soul_path
    )}
