"""Pure-логика нормализации RSS/Atom-записи → поля messages. Без сети (feedparser/httpx — в поллере).

Дедуп — тем же content_hash(title, url), что и TG. Картинка записи (remote URL) отдаётся отдельно —
поллер её скачивает в media_dir, чтобы media_path/publish работали единообразно с TG.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from ..telegram.normalize import content_hash

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t]*\n[ \t]*")
# Закрывающие блочные теги и <br> → перевод строки, чтобы абзацы статьи не склеивались в кашу
# (диалог ленты рендерит plain-текст с pre-wrap).
_BLOCK_BREAK = re.compile(r"</(?:p|div|li|h[1-6]|blockquote|ul|ol|tr)>|<br\s*/?>", re.IGNORECASE)


def strip_html(s: str | None) -> str:
    """Грубо снять теги + схлопнуть пробелы, сохранив переводы строк между абзацами.
    Сущности декодируем полностью (html.unescape): числовые (&#8230; = …) и именованные —
    текст рендерится в UI plain-узлом, сырые сущности иначе торчат как есть."""
    if not s:
        return ""
    import html as _html

    text = _BLOCK_BREAK.sub("\n", s)
    text = _TAG.sub(" ", text)
    text = _html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = _WS.sub("\n", text)
    return re.sub(r"\n{2,}", "\n", text).strip()


def feed_host(url: str) -> str:
    return (urlparse(url).hostname or "").replace("www.", "") or "rss"


def pick_image(entry: dict) -> str | None:
    """Первый URL картинки записи: media_thumbnail / media_content(image) / enclosure(image)."""
    for item in entry.get("media_thumbnail") or []:
        if item.get("url"):
            return item["url"]
    for item in entry.get("media_content") or []:
        if item.get("url") and str(item.get("type", "")).startswith("image"):
            return item["url"]
    for link in entry.get("links") or []:
        if link.get("rel") == "enclosure" and str(link.get("type", "")).startswith("image") and link.get("href"):
            return link["href"]
    return None


def _published(entry: dict, now: datetime) -> datetime:
    st = entry.get("published_parsed") or entry.get("updated_parsed")
    if st:
        try:
            return datetime(*st[:6], tzinfo=timezone.utc)
        except (ValueError, TypeError):
            pass
    return now


def parse_entry(
    entry: dict, *, feed_title: str, host: str, now: datetime
) -> tuple[dict, str | None] | tuple[None, None]:
    """(поля messages без media, image_url) либо (None, None), если запись негодная (нет title/url)."""
    title = (entry.get("title") or "").strip()
    url = (entry.get("link") or "").strip()
    if not title or not url:
        return None, None
    # Полный текст статьи фиды кладут в content:encoded / Atom <content> (feedparser: entry.content[].value);
    # summary/description — часто лишь тизер. Берём самый содержательный вариант.
    candidates = [c.get("value") for c in (entry.get("content") or []) if isinstance(c, dict)]
    candidates += [entry.get("summary"), entry.get("description")]
    text = max((strip_html(raw) for raw in candidates if raw), key=len, default="") or title
    fields = {
        "source_type": "rss",
        "channel_key": f"rss:{host}",
        "channel_title": feed_title or host,
        "title": title[:300],
        "text": text,
        # html пустой: сырой фидовый HTML не лезет в UI-whitelist (теряет <p> без переносов),
        # диалог рендерит plain text с pre-wrap — переносы из strip_html сохраняются.
        "html": "",
        "url": url[:500],
        "media": [],
        "hash": content_hash(title, url),
        "status": "pending",
        "received_at": _published(entry, now),
    }
    return fields, pick_image(entry)
