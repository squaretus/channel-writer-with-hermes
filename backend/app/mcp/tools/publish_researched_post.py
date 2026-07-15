from __future__ import annotations

from app.mcp.registry import tool


@tool(category="Публикация")
async def publish_researched_post(
    text: str,
    source_message_ids: list[str],
    research_refs: list[str],
    summary: str,
    topics: list[str],
    media_path: str | None = None,
) -> dict:
    """АВТОНОМНАЯ публикация исследованного поста (cron). Реально шлёт ботом РОВНО один пост.
    research_refs — id из read_url (нужно ≥2 разных домена); source_message_ids — новости ленты
    (пометятся posted); summary/topics — память против репоста. Backend сам добавляет строку
    источников и проверяет качество (не собирай footer вручную). next_action=rewrite_once → перепиши
    текст и вызови ещё раз (МАКСИМУМ один повтор); stop_without_post → тему пропустить. Владельцу
    отчёт НЕ шлётся."""
    from app.services.autopublish import publish_researched

    return await publish_researched(
        text=text,
        source_message_ids=source_message_ids or [],
        research_refs=research_refs or [],
        summary=summary,
        topics=topics or [],
        media_path=media_path,
    )
