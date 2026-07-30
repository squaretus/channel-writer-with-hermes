from __future__ import annotations

from app.database import SessionLocal
from app.mcp.registry import tool


@tool(category="Почта")
async def mail_streams(kind: str = "", min_count: int = 1, limit: int = 60) -> dict:
    """Потоки писем с их решениями → {ok, streams}. kind: newsletter|service|person|system|"" (все).
    decision показывает, что уже решено: queued|keep_forever|unsubscribed|ignored|null. Поток с
    keep_forever или unsubscribed НЕ предлагай — владелец уже решил."""
    async with SessionLocal() as session:
        from app.services.mail_streams import list_streams

        rows = await list_streams(session, kind=(kind or None), limit=max(1, min(int(limit), 200)))
    floor = max(1, int(min_count))
    rows = [r for r in rows if r["msg_count"] >= floor]
    return {
        "ok": True,
        "streams": [
            {
                "id": r["id"],
                "name": r["display_name"] or r["stream_key"],
                "kind": r["kind"],
                "messages": r["msg_count"],
                "unread": r["unread_count"],
                "in_spam": r["spam_count"],
                "last_seen": r["last_seen_at"].isoformat() if r["last_seen_at"] else None,
                "can_unsubscribe": bool(r["unsubscribe_url"] or r["unsubscribe_mailto"]),
                "decision": r["decision"],
            }
            for r in rows
        ],
    }
