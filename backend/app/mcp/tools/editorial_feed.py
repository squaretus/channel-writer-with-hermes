from __future__ import annotations

from app.database import SessionLocal
from app.mcp.helpers import _msg_dict, _post_meta_dict
from app.mcp.registry import tool
from app.mcp.registry import MCP_PROFILE
from app.services import editorial_feed as feed_svc
from app.services import editorial_runs
from app.services import messages as messages_svc
from app.services import posts as posts_svc
from app.telegram.normalize import is_ad


@tool(category="Сбор/лента")
async def editorial_feed(limit: int = 24, offset: int = 0) -> dict:
    """Открой редакционный проход и получи ленту для выбора темы (автономный cron; начинай с него).
    Telegram listener и RSS дают равноправные кандидаты и дальше исследуются одинаково. Окно
    РАЗНООБРАЗНОЕ по источникам: один канал не занимает его целиком. Тему не фильтруем и не ранжируем
    по теме — выбираешь ты.
    Возвращает {run_id, now, news, feed_shape, recent_posts}: run_id передашь в
    publish_researched_post; feed_shape.by_source показывает перекос ленты; recent_posts — что уже
    вышло за сутки (сверься, чтобы не повторить). Нужно шире — увеличь limit (1..40) или листай offset."""
    # Дешёвые проверки — до сбора ленты и траты цикла ресёрча: выключенный/ненастроенный редактор
    # не должен запускать research.
    from app.config import settings
    from app.services.autopublish import posting_configuration_error
    from app.services.editorial_control import editorial_enabled

    enabled, disabled_reason = await editorial_enabled()
    if not enabled:
        return {"ok": False, "error": f"редактор остановлен: {disabled_reason or 'отключён владельцем'}",
                "next_action": "stop"}
    config_error = posting_configuration_error(
        autopublish_enabled=settings.tg_autopublish_enabled,
        bot_token=settings.tg_bot_token, target_channel=settings.tg_target_channel,
    )
    if config_error:
        return {"ok": False, "error": config_error, "next_action": "stop"}

    limit = max(1, min(int(limit), 40))
    offset = max(0, min(int(offset), 300))

    async with SessionLocal() as session:
        # берём с запасом: is_ad — python-фильтр, плюс диверсификация тасует окно
        rows = await messages_svc.list_pending(session, limit=(offset + limit) * 8)
        total = await messages_svc.count_pending(session)
        fresh = [m for m in rows if not is_ad(m.title, m.text)]
        picked = feed_svc.diversify(fresh[offset:], limit=limit)
        shape = feed_svc.feed_shape(picked, total)
        recent = await posts_svc.recent_posted(session, hours=48, limit=20)
        news = [_msg_dict(m) for m in picked]
        run = await editorial_runs.open_or_resume_slot(
            session, kind="news", origin=editorial_runs.origin_for_mcp_profile(MCP_PROFILE),
            candidates=[{"id": n["id"], "channel": n["channel"], "title": n["title"]} for n in news],
            feed_shape=shape,
        )

    from datetime import datetime, timezone

    return {
        "run_id": str(run.id),
        "slot_started_at": run.slot_started_at.isoformat(),
        "slot_status": run.status,
        "slot_outcome": run.outcome,
        "now": datetime.now(timezone.utc).isoformat(),
        "news": news,
        "feed_shape": shape,
        "recent_posts": [_post_meta_dict(p) for p in recent],
    }
