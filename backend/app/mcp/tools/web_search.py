from __future__ import annotations

import httpx

from app.config import settings
from app.mcp.registry import tool


@tool(category="Сбор/лента")
async def web_search(query: str, limit: int = 5, time_range: str = "year") -> dict:
    """Веб-поиск — первый шаг ресёрча под пост: выбери 1-2 внешних первоисточника (не телеграм)
    и прочитай их через read_url. time_range: day|week|month|year (дефолт) или "" — без ограничения.
    Возвращает {ok, results:[{title, url, snippet, date}]}."""
    base = (settings.searxng_url or "").rstrip("/")
    if not base:
        return {"ok": False, "error": "SEARXNG_URL не настроен"}
    params = {"q": query, "format": "json", "language": "ru", "safesearch": "0"}
    if time_range in ("day", "week", "month", "year"):
        params["time_range"] = time_range
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(f"{base}/search", params=params)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"SearXNG недоступен: {e}"[:200]}
    if r.status_code != 200:
        return {"ok": False, "error": f"SearXNG HTTP {r.status_code}"}
    try:
        rows = (r.json() or {}).get("results", [])
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "не удалось разобрать ответ SearXNG"}
    results = [
        {
            "title": (x.get("title") or "").strip(),
            "url": x.get("url") or "",
            "snippet": (x.get("content") or "").strip()[:300],
            "date": x.get("publishedDate"),  # дата публикации, если SearXNG её отдал (для проверки свежести)
        }
        for x in rows[: max(1, min(limit, 15))]
        if x.get("url")
    ]
    if not results:
        return {"ok": False, "error": "ничего не найдено"}
    return {"ok": True, "results": results}
