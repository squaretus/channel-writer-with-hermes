from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _msg_dict
from app.mcp.registry import tool
from app.services import messages as messages_svc


@tool(category="Сбор/лента")
async def get_pending(limit: int = 5, offset: int = 0) -> dict:
    """Верни неразобранные новости ленты источников (status=pending), свежие первыми.
    ВАЖНО: смотри total_pending в ответе — это ВСЯ лента; тебе показано только окно limit/offset.
    Нужно больше — передай limit (1..30) и листай offset (limit, 2*limit, …), не решай
    «новостей нет» по одному дефолтному вызову.
    text — превью 300 символов (text_truncated=true → полный текст через read_message(id)).
    id новости → source_message_ids, media_path → media_path в save_draft/publish.
    Возвращает {news: [...], showing, total_pending, has_more}."""
    from app.telegram.normalize import is_ad

    limit = max(1, min(int(limit), 30))
    offset = max(0, min(int(offset), 300))
    # Фильтруем рекламу/промо ДО агента: тянем с запасом (окно покрывает и offset), отсеиваем is_ad.
    async with SessionLocal() as session:
        rows = await messages_svc.list_pending(session, limit=(offset + limit) * 6)
        total = await messages_svc.count_pending(session)
    news = [m for m in rows if not is_ad(m.title, m.text)][offset:offset + limit]
    return {
        "news": [_msg_dict(m) for m in news],
        "showing": len(news),
        "total_pending": total,  # всего неразобранных (до фильтра рекламы) — есть куда листать
        "has_more": offset + len(news) < total,
    }
