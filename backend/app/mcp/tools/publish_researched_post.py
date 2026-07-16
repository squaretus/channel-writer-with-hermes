from __future__ import annotations

from app.mcp.registry import tool


@tool(category="Публикация")
async def publish_researched_post(
    text: str,
    source_message_ids: list[str],
    research_refs: list[str],
    summary: str,
    topics: list[str],
    run_id: str,
    rationale: str = "",
    media_path: str | None = None,
) -> dict:
    """АВТОНОМНАЯ публикация исследованного поста (cron). Реально шлёт ботом РОВНО один пост.
    run_id — из editorial_feed (за проход выходит один пост; после успеха вызовы → run_closed).
    rationale — 1-2 фразы, почему тема стоит поста: ничего не блокирует, остаётся в истории прохода.
    research_refs — id из read_url (нужно ≥2 разных домена); source_message_ids — новости ленты
    (пометятся posted); summary/topics — память против репоста. Backend сам добавляет строку
    источников (footer вручную не собирай). Длину/структуру/стиль он НЕ навязывает — вернёт warnings,
    решаешь ты. next_action: rewrite_once → перепиши текст и вызови ещё раз (МАКСИМУМ один повтор);
    reread_sources → квитанции протухли, перечитай URL через read_url; stop_without_post → эту тему
    пропустить (можно взять следующего кандидата). Владельцу отчёт НЕ шлётся."""
    from app.services.autopublish import publish_researched

    return await publish_researched(
        text=text,
        source_message_ids=source_message_ids or [],
        research_refs=research_refs or [],
        summary=summary,
        topics=topics or [],
        media_path=media_path,
        run_id=run_id,
        rationale=rationale,
    )
