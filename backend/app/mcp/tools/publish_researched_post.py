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
    image_ref: str | None = None,
    evidence: list[dict] | None = None,  # принимается для совместимости, больше не используется
) -> dict:
    """АВТОНОМНАЯ публикация исследованного поста (cron). Реально шлёт ботом РОВНО один пост.
    run_id — из editorial_feed. rationale — 1-2 фразы, почему тема стоит поста: ничего не блокирует,
    остаётся в истории прохода. research_refs — id прочитанных URL из read_url (сколько нужно, столько
    и бери: хоть 1, хоть 10 — решаешь ты; в footer попадут реально прочитанные внешние источники, без
    Telegram). source_message_ids — новости ленты (пометятся posted); summary/topics — память против
    репоста. Backend сам добавляет строку источников (footer вручную не собирай). Цитаты в тексте
    оформляй Markdown-строкой `> …` — станут нативной Telegram-цитатой. Сгенерированную иллюстрацию
    передавай только как image_ref из generate_editorial_image; image_ref и media_path
    взаимоисключающие. Длину/структуру/стиль backend НЕ навязывает — решаешь ты. Единственный
    контент-блок — дубль того же материала (outcome=duplicate_event → возьми другую тему).
    next_action=stop_without_post → тему пропустить. Владельцу отчёт НЕ шлётся."""
    from app.services.autopublish import publish_researched

    return await publish_researched(
        text=text,
        source_message_ids=source_message_ids or [],
        research_refs=research_refs or [],
        summary=summary,
        topics=topics or [],
        media_path=media_path,
        image_ref=image_ref,
        run_id=run_id,
        rationale=rationale,
    )
