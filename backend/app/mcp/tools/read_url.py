from __future__ import annotations

import httpx

from app.config import settings
from app.mcp.registry import tool

_UA = "Mozilla/5.0 (compatible; tgchan-reader/1.0)"


def _extract_article(html: str, url: str) -> dict:
    """ЧИСТАЯ (без сети): вычистить статью из HTML через trafilatura → {ok, url, title, date, text}.
    Экстрактор один и тот же поверх любого HTML — хоть httpx-GET, хоть отрендеренного CloakBrowser'ом."""
    import trafilatura

    text = trafilatura.extract(html, include_comments=False, include_tables=False, favor_recall=True) or ""
    title = ""
    date = None
    try:
        md = trafilatura.extract_metadata(html)
        if md:
            title = md.title or ""
            date = md.date or None  # дата публикации статьи (YYYY-MM-DD) — для проверки свежести
    except Exception:  # noqa: BLE001
        pass
    text = text.strip()
    truncated = len(text) > 6000  # обрезаем — не раздувать контекст модели
    text = text[:6000]
    if not text:
        return {"ok": False, "error": "не удалось извлечь читаемый текст со страницы"}
    return {"ok": True, "url": url, "title": title, "date": date, "text": text, "text_truncated": truncated}


async def _fetch_cloak(url: str) -> str | None:
    """ГРАНИЦА (браузер): отрендерить страницу CloakBrowser'ом (обход бот-детекта) → HTML.
    Коннектимся к сервису cloakserve по CDP (локальный Chromium не нужен). Любая ошибка/таймаут → None."""
    base = (settings.cloak_cdp_url or "").rstrip("/")
    if not base:
        return None
    from playwright.async_api import async_playwright

    pw = None
    browser = None
    try:
        pw = await async_playwright().start()
        browser = await pw.chromium.connect_over_cdp(base)
        page = await browser.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            return await page.content()
        finally:
            await page.close()
    except Exception:  # noqa: BLE001
        return None
    finally:
        if browser is not None:
            try:
                await browser.close()
            except Exception:  # noqa: BLE001
                pass
        if pw is not None:
            try:
                await pw.stop()
            except Exception:  # noqa: BLE001
                pass


async def _fetch_httpx(url: str) -> str | None:
    """ГРАНИЦА (сеть): простой GET через httpx — emergency-фолбэк, если cloak недоступен.
    Берёт только простые страницы (без JS/бот-защит). Не-200/пусто/ошибка → None."""
    try:
        async with httpx.AsyncClient(
            timeout=25, follow_redirects=True, headers={"User-Agent": _UA}
        ) as client:
            r = await client.get(url)
    except Exception:  # noqa: BLE001
        return None
    if r.status_code != 200 or not r.text:
        return None
    return r.text


@tool(category="Сбор/лента")
async def read_url(url: str) -> dict:
    """Скачай страницу и верни чистый текст статьи: {ok, title, date, text} — факты для поста
    после web_search. Смотри date: статью старше ~3 месяцев не выдавай за свежую новость."""
    from app.services.net_guard import UnsafeUrlError, assert_public_url_async
    from app.telegram.normalize import is_telegram_url

    if is_telegram_url(url):
        return {
            "ok": False,
            "error": "это ссылка на телеграм-пост, а НЕ внешняя статья. НЕ читай её и НЕ ставь в «Источник». "
            "ПОЛНЫЙ текст новости ленты бери тулом read_message(message_id). Внешний первоисточник "
            "(arxiv, блог автора, СМИ) ищи через web_search и читай ЕГО.",
        }

    try:
        await assert_public_url_async(url)
    except UnsafeUrlError as e:
        return {"ok": False, "error": f"адрес заблокирован: {e}"}

    html = await _fetch_cloak(url)
    if html is None:
        html = await _fetch_httpx(url)
    if html is None:
        return {"ok": False, "error": "не удалось скачать страницу (cloak и httpx недоступны/заблокированы)"}
    return _extract_article(html, url)
