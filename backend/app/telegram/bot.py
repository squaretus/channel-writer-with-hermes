"""Граница: постинг в TG-канал через Bot API (бот, НЕ юзер-аккаунт).

Юзер-аккаунт остаётся read-only (риск бана) — писать в канал можно только ботом.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from pathlib import Path
from typing import NamedTuple

import httpx

TG_CAPTION_LIMIT = 1024
UGUU_UPLOAD = "https://uguu.se/upload.php"


class SentPost(NamedTuple):
    """Результат публикации: id ГЛАВНОГО сообщения, id сообщения-КАРТИНКИ (если фото отдельным сообщением),
    и preview_url — telegra.ph-ссылка картинки, если пост сделан одним сообщением с web-preview (картинка сверху).
    Короткий фото+подпись → main==photo. Длинный с превью → photo None, preview_url задан. Без фото → оба None."""
    main_id: str
    photo_id: str | None
    preview_url: str | None = None


async def upload_image_public(image_path: str) -> str | None:
    """Залить картинку на публичный хост (uguu.se) → прямой URL для link-preview Telegram. None при ошибке.
    Нужно для одного сообщения «картинка сверху + длинный текст». telegra.ph заблокирован DPI → uguu."""
    try:
        content = await asyncio.to_thread(Path(image_path).read_bytes)
        files = {"files[]": (Path(image_path).name, content, "image/jpeg")}
        headers = {"User-Agent": "Mozilla/5.0 (compatible; tgchan-reader/1.0)"}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(UGUU_UPLOAD, files=files, headers=headers)
        data = resp.json()
        if resp.status_code == 200 and data.get("success"):
            url = ((data.get("files") or [{}])[0] or {}).get("url")
            return url if url and url.startswith("http") else None
        return None
    except Exception:  # noqa: BLE001
        return None

_MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_MD_CODE = re.compile(r"`([^`]+)`")
_MD_BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
_MD_ITALIC = re.compile(r"\*([^*\n]+)\*")
_MD_HEAD = re.compile(r"^#{1,6}\s+(.+)$", re.M)
_MD_QUOTE = re.compile(r"^\s*>(?P<exp>[>!])?\s?(?P<body>.*)$")


def _blockquotes_to_sentinels(text: str) -> str:
    """Собрать смежные Markdown-строки `> …` в один blockquote-сентинел. Маркер `>>`/`>!` в первой
    строке блока → разворачиваемая цитата. Сентинелы (\\x00) переживают html.escape и inline-разметку;
    в теги их разворачиваем в конце. Инлайн `>` в середине строки цитатой НЕ считается."""
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        if not lines[i].lstrip().startswith(">"):
            out.append(lines[i])
            i += 1
            continue
        expandable = False
        body: list[str] = []
        while i < len(lines) and lines[i].lstrip().startswith(">"):
            m = _MD_QUOTE.match(lines[i])
            if m.group("exp") and not body:
                expandable = True
            body.append(m.group("body"))
            i += 1
        open_tag = "\x00QE\x00" if expandable else "\x00Q\x00"
        out.append(open_tag + "\n".join(body) + "\x00/Q\x00")
    return "\n".join(out)


def md_to_html(text: str) -> str:
    """Мини-конвертер CommonMark-разметки модели (`**жирный**`, `*курсив*`, `` `код` ``, ссылки, `#`,
    цитаты `> …`) в Telegram HTML. HTML надёжнее MarkdownV2 — не требует экранировать пунктуацию.
    `> ` в начале строки → нативный `<blockquote>` (`>> `/`>! ` → `<blockquote expandable>`).
    Подчёркивания (`_`) НЕ трогаем намеренно, чтобы не ломать snake_case-идентификаторы."""
    links: list[tuple[str, str]] = []
    codes: list[str] = []

    def _stash_link(m: re.Match) -> str:
        links.append((m.group(1), m.group(2)))
        return f"\x00L{len(links) - 1}\x00"

    def _stash_code(m: re.Match) -> str:
        codes.append(m.group(1))
        return f"\x00C{len(codes) - 1}\x00"

    text = _blockquotes_to_sentinels(text)
    text = _MD_LINK.sub(_stash_link, text)
    text = _MD_CODE.sub(_stash_code, text)
    text = html.escape(text, quote=False)
    text = _MD_BOLD.sub(r"<b>\1</b>", text)
    text = _MD_ITALIC.sub(r"<i>\1</i>", text)
    text = _MD_HEAD.sub(r"<b>\1</b>", text)
    for i, code in enumerate(codes):
        text = text.replace(f"\x00C{i}\x00", f"<code>{html.escape(code, quote=False)}</code>")
    for i, (label, href) in enumerate(links):
        text = text.replace(
            f"\x00L{i}\x00", f'<a href="{html.escape(href)}">{html.escape(label, quote=False)}</a>'
        )
    text = text.replace("\x00QE\x00", "<blockquote expandable>").replace("\x00Q\x00", "<blockquote>")
    text = text.replace("\x00/Q\x00", "</blockquote>")
    return text


def _preview_options(link_preview_url: str | None, disable_preview: bool) -> dict:
    """link_preview_options для Bot API: наша картинка сверху (url+prefer_large+show_above) или отключить превью."""
    if link_preview_url:
        return {"url": link_preview_url, "prefer_large_media": True, "show_above_text": True}
    return {"is_disabled": bool(disable_preview)}


async def send_message(
    bot_token: str,
    chat_id: str,
    text: str,
    *,
    disable_preview: bool = False,
    parse_mode: str | None = "HTML",
    link_preview_url: str | None = None,
) -> str:
    """Шлёт текст в канал ботом. parse_mode=None → чистый текст (безопасно для вывода модели).
    link_preview_url → картинка сверху через web-preview (один пост с медиа+длинным текстом).
    Возвращает external message_id. Кидает при ошибке API."""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload: dict = {
        "chat_id": chat_id,
        "text": text,
        "link_preview_options": _preview_options(link_preview_url, disable_preview),
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json=payload)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram Bot API: {data.get('description', data)}")
    return str(data["result"]["message_id"])


async def send_photo(
    bot_token: str, chat_id: str, photo_path: str, *, caption: str = "", parse_mode: str | None = None
) -> str:
    """Шлёт фото файлом (multipart) с подписью. caption у Telegram ≤1024 симв. — режем.
    Возвращает external message_id. Кидает при ошибке API."""
    url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
    content = await asyncio.to_thread(Path(photo_path).read_bytes)
    data: dict = {"chat_id": chat_id}
    if caption:
        data["caption"] = caption[:1024]
    if parse_mode:
        data["parse_mode"] = parse_mode
    files = {"photo": (Path(photo_path).name, content, "image/jpeg")}
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, data=data, files=files)
    payload = resp.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram Bot API: {payload.get('description', payload)}")
    return str(payload["result"]["message_id"])


async def delete_message(bot_token: str, chat_id: str, message_id: int) -> bool:
    """Удалить сообщение в канале ботом (deleteMessage). Бот удаляет только там, где он админ (наш канал).
    Telegram не даёт удалять сообщения старше 48 ч. Кидает при ошибке API."""
    url = f"https://api.telegram.org/bot{bot_token}/deleteMessage"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json={"chat_id": chat_id, "message_id": int(message_id)})
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram Bot API: {data.get('description', data)}")
    return True


async def _edit(bot_token: str, method: str, chat_id: str, message_id: int, field: str, value: str,
                parse_mode: str | None, extra: dict | None = None) -> bool:
    """Общий вызов editMessageText/editMessageCaption. Кидает при ошибке API."""
    url = f"https://api.telegram.org/bot{bot_token}/{method}"
    payload: dict = {"chat_id": chat_id, "message_id": int(message_id), field: value}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if extra:
        payload.update(extra)
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json=payload)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram Bot API: {data.get('description', data)}")
    return True


async def edit_message_text(bot_token: str, chat_id: str, message_id: int, text: str,
                            *, parse_mode: str | None = "HTML", link_preview_url: str | None = None) -> bool:
    """editMessageText — правка текстового сообщения (не работает на фото+подпись). link_preview_url —
    сохранить/поставить картинку-превью сверху (для постов-с-превью, чтобы правка текста не сбросила картинку)."""
    extra = {"link_preview_options": _preview_options(link_preview_url, disable_preview=False)} if link_preview_url else None
    return await _edit(bot_token, "editMessageText", chat_id, message_id, "text", text, parse_mode, extra)


async def edit_message_caption(bot_token: str, chat_id: str, message_id: int, caption: str,
                               *, parse_mode: str | None = "HTML") -> bool:
    """editMessageCaption — правка подписи под фото (≤1024 симв.)."""
    return await _edit(bot_token, "editMessageCaption", chat_id, message_id, "caption",
                       caption[:TG_CAPTION_LIMIT], parse_mode)


async def edit_post(bot_token: str, chat_id: str, message_id: int, text: str,
                    *, link_preview_url: str | None = None) -> bool:
    """Обновить текст опубликованного поста. Пост может быть текстовым сообщением (editMessageText) или
    фото+подпись (editMessageCaption) — пробуем оба. link_preview_url — для постов-с-превью: сохранить
    картинку сверху при правке текста. Рендерит разметку (HTML) с фолбэком на чистый текст."""
    html_text = md_to_html(text)
    try:
        return await edit_message_text(bot_token, chat_id, message_id, html_text,
                                       parse_mode="HTML", link_preview_url=link_preview_url)
    except RuntimeError:
        pass
    try:
        return await edit_message_caption(bot_token, chat_id, message_id, html_text, parse_mode="HTML")
    except RuntimeError:
        try:
            return await edit_message_text(bot_token, chat_id, message_id, text, parse_mode=None,
                                           link_preview_url=link_preview_url)
        except RuntimeError:
            return await edit_message_caption(bot_token, chat_id, message_id, text, parse_mode=None)


async def edit_message_media(bot_token: str, chat_id: str, message_id: int, photo_path: str,
                             *, caption: str | None = None, parse_mode: str | None = "HTML") -> bool:
    """editMessageMedia — ЗАМЕНИТЬ картинку в сообщении-фото. Работает только если у сообщения УЖЕ есть медиа
    (в текстовое фото так не добавить). caption передаём, чтобы у поста фото+подпись подпись не пропала."""
    media_obj: dict = {"type": "photo", "media": "attach://photo0"}
    if caption is not None:
        media_obj["caption"] = caption[:TG_CAPTION_LIMIT]
        if parse_mode:
            media_obj["parse_mode"] = parse_mode
    url = f"https://api.telegram.org/bot{bot_token}/editMessageMedia"
    content = await asyncio.to_thread(Path(photo_path).read_bytes)
    data = {"chat_id": chat_id, "message_id": str(int(message_id)), "media": json.dumps(media_obj)}
    files = {"photo0": (Path(photo_path).name, content, "image/jpeg")}
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(url, data=data, files=files)
    payload = resp.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram Bot API: {payload.get('description', payload)}")
    return True


async def send_post(
    bot_token: str, chat_id: str, text: str, *, media_path: str | None = None
) -> SentPost:
    """Единый путь публикации поста в канал: рендерит разметку модели (HTML) и НЕ теряет текст.
    Короткий пост с картинкой → одно фото+подпись; длинный (>1024) с картинкой → ОДИН пост с картинкой
    сверху через telegra.ph+web-preview (фолбэк: фото + текст двумя сообщениями); без картинки → текстом.
    Возвращает SentPost(main_id, photo_id, preview_url) — для будущей правки."""
    html_text = md_to_html(text)
    has_media = bool(media_path) and Path(media_path).is_file()

    if has_media and len(text) <= TG_CAPTION_LIMIT:
        try:
            mid = await send_photo(bot_token, chat_id, media_path, caption=html_text, parse_mode="HTML")
        except RuntimeError:
            mid = await send_photo(bot_token, chat_id, media_path, caption=text[:TG_CAPTION_LIMIT])
        return SentPost(main_id=mid, photo_id=mid)

    if has_media:
        preview = await upload_image_public(media_path)
        if preview:
            try:
                mid = await send_message(bot_token, chat_id, html_text, parse_mode="HTML", link_preview_url=preview)
                return SentPost(main_id=mid, photo_id=None, preview_url=preview)
            except RuntimeError:
                pass

    photo_id: str | None = None
    if has_media:
        try:
            photo_id = await send_photo(bot_token, chat_id, media_path, caption="")
        except RuntimeError:
            photo_id = None

    # Фото уже ушло отдельным сообщением → гасим автопревью, иначе Telegram сделает второе превью
    # по ссылке из футера «Источники» (og:image = та же картинка) и она задвоится.
    no_preview = bool(photo_id)
    try:
        main_id = await send_message(bot_token, chat_id, html_text, parse_mode="HTML", disable_preview=no_preview)
    except RuntimeError:
        main_id = await send_message(bot_token, chat_id, text, parse_mode=None, disable_preview=no_preview)
    return SentPost(main_id=main_id, photo_id=photo_id)
