from __future__ import annotations

import httpx

from app.config import settings
from app.mcp.registry import tool
from app.services.web_media import download_article_image, extract_image_url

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
            date = md.date or None
    except Exception:  # noqa: BLE001
        pass
    text = text.strip()
    truncated = len(text) > 6000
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


def _domain_of(url: str) -> str:
    from urllib.parse import urlparse

    host = urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def _parse_published(date) -> "datetime | None":
    from datetime import datetime, timezone

    if not date:
        return None
    try:
        return datetime.strptime(str(date)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


async def _save_receipt(
    url: str,
    result: dict,
    image_url: str | None,
    media_path: str | None,
) -> None:
    """Записать research-квитанцию (ResearchRead) и проставить research_ref. Ошибки БД глушим —
    учёт не должен ронять сам тул (тогда просто нет research_ref)."""
    try:
        from app.database import SessionLocal
        from app.models.research_read import ResearchRead
        from app.services.editorial_evidence import snapshot_text

        snapshot, content_hash = snapshot_text(result.get("text") or "")

        row = ResearchRead(
            url=url,
            domain=result["domain"],
            title=(result.get("title") or "")[:300],
            published_at=_parse_published(result.get("date")),
            image_url=image_url,
            media_path=media_path,
            content_snapshot=snapshot,
            content_hash=content_hash,
        )
        async with SessionLocal() as session:
            session.add(row)
            await session.commit()
            await session.refresh(row)
        result["research_ref"] = str(row.id)
    except Exception:  # noqa: BLE001
        pass


@tool(category="Сбор/лента")
async def read_url(
    url: str,
    include_image: bool = False,
) -> dict:
    """Скачай статью → {ok, title, date, text, domain, image_url, research_ref}. research_ref
    подтверждает прочтение (нужен для источников поста). Backend не присваивает материалу класс
    надёжности: оценивай согласованность материалов по существу. include_image=true — скачать
    картинку статьи (media_path). Статью старше ~3 месяцев не выдавай за свежую (смотри date)."""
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

    result = _extract_article(html, url)
    if not result.get("ok"):
        return result

    result["canonical_url"] = url
    result["domain"] = _domain_of(url)
    image_url = extract_image_url(html, url)
    result["image_url"] = image_url
    if include_image and image_url:
        result["media_path"] = await download_article_image(image_url, media_dir=settings.media_dir)

    await _save_receipt(
        url,
        result,
        image_url,
        result.get("media_path"),
    )
    return result
