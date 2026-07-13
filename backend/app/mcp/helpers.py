"""Общие хелперы MCP-тулов: пути картинок, настоящая ссылка на пост, отправка в канал. Вынесены из
монолита mcp_main, чтобы тулы в ``app/mcp/tools/*`` их переиспользовали. Часть — чистый I/O
(``_media_path`` / ``_newest_image`` / ``_channel_post_url``), тестируется без сети."""
from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.telegram import bot as tg_bot

_IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def _media_path(media: list | None) -> str | None:
    """Локальный путь картинки для MEDIA:-тега Hermes (первое фото новости).

    В БД src хранится как /api/v1/media/<dir>/<file>; на диске (и в контейнере hermes,
    где volume tgchan_media примонтирован в media_dir) это <media_dir>/<dir>/<file>.
    Отдаём только фото (video/file — превью-thumbnail, в канал их не прикладываем).
    """
    for item in media or []:
        if item.get("type") == "photo" and item.get("src"):
            rel = item["src"].removeprefix("/api/v1/media")
            return f"{settings.media_dir.rstrip('/')}{rel}"
    return None


def _parse_source_ids(
    source_message_id: str | None, source_message_ids: "list[str] | None"
) -> "list[uuid.UUID]":
    """PURE: смерджить легаси-аргумент и список источников — одиночный ПЕРВЫМ, дедуп с сохранением
    порядка, невалидные UUID молча пропускаем (модель может прислать мусор)."""
    import uuid

    out: "list[uuid.UUID]" = []
    for raw in [source_message_id, *(source_message_ids or [])]:
        if not raw:
            continue
        try:
            mid = uuid.UUID(str(raw))
        except ValueError:
            continue
        if mid not in out:
            out.append(mid)
    return out


async def _resolve_media_path(mids: "list[uuid.UUID]", media_path: str | None) -> str | None:
    """Если агент не передал media_path, но указал источники — подставить картинку ПЕРВОЙ новости,
    у которой она есть (порядок mids сохраняется: первый источник — главный). Гард против
    «потерянной картинки»: image приложится, даже если модель забыла аргумент media_path."""
    if media_path or not mids:
        return media_path
    from sqlalchemy import select

    from app.models.message import Message
    async with SessionLocal() as session:
        rows = (await session.execute(select(Message).where(Message.id.in_(mids)))).scalars()
        by_id = {m.id: m for m in rows}
    for mid in mids:  # порядок mids сохраняется: первый источник — главный
        src = by_id.get(mid)
        path = _media_path(src.media) if src is not None else None
        if path:
            return path
    return None


async def _existing_message_ids(session, mids: "list[uuid.UUID]") -> "list[uuid.UUID]":
    """Оставить только id реально существующих новостей (порядок сохраняется). Модель может
    прислать несуществующий/удалённый id — FK на него в post_sources откатил бы ВСЮ запись
    (так 09.07 потеряли строку поста после уже сделанной отправки в канал)."""
    if not mids:
        return []
    from sqlalchemy import select

    from app.models.message import Message

    rows = (await session.execute(select(Message.id).where(Message.id.in_(mids)))).scalars().all()
    existing = set(rows)
    return [m for m in mids if m in existing]


async def _source_urls(session, mids: "list[uuid.UUID]") -> "list[str]":
    """Внешние url новостей-источников (для служебного сообщения владельцу); t.me и пустые не берём."""
    if not mids:
        return []
    from sqlalchemy import select

    from app.models.message import Message
    from app.telegram.normalize import is_telegram_url

    rows = (await session.execute(select(Message).where(Message.id.in_(mids)))).scalars()
    by_id = {m.id: m for m in rows}
    out: list[str] = []
    for mid in mids:  # порядок источников сохраняется
        m = by_id.get(mid)
        if m is not None and m.url and not is_telegram_url(m.url):
            out.append(m.url)
    return out


async def _resolve_draft(session, draft_id: str | None):
    """(draft, error): черновик по draft_id или ПОСЛЕДНИЙ (draft_id=None). Не найден/не черновик → error."""
    import uuid as _uuid

    from app.models.post import Post
    from app.services import posts as posts_svc

    if draft_id:
        try:
            pid = _uuid.UUID(str(draft_id))
        except ValueError:
            return None, f"неверный draft_id: {draft_id}"
        post = await session.get(Post, pid)
        if post is None or post.status != "draft":
            return None, f"черновик {draft_id} не найден (возможно, уже опубликован/отклонён/удалён)"
        return post, None
    draft = await posts_svc.latest_draft(session)
    if draft is None:
        return None, "нет черновика на одобрении"
    return draft, None


async def _draft_dict(session, draft) -> dict:
    """Единая форма ответа по черновику (для get_latest_draft / get_draft):
    draft_id, text, media_path, sources (message_id + url)."""
    from sqlalchemy import select

    from app.models.message import Message
    from app.services import posts as posts_svc

    mids = await posts_svc.post_source_ids(session, draft.id)
    sources: list[dict] = []
    if mids:
        rows = (await session.execute(select(Message).where(Message.id.in_(mids)))).scalars()
        by_id = {m.id: m for m in rows}
        sources = [
            {"message_id": str(mid), "url": by_id[mid].url if mid in by_id else None}
            for mid in mids
        ]
    return {
        "ok": True,
        "draft_id": str(draft.id),
        "text": draft.text,
        "media_path": posts_svc.draft_media_path(draft),
        "source_message_id": sources[0]["message_id"] if sources else None,
        "source_url": sources[0]["url"] if sources else None,
        "source_message_ids": [s["message_id"] for s in sources],
        "sources": sources,
    }


async def _notify_owner_draft(
    draft_id,
    text: str,
    has_media: bool,
    source_urls: "list[str]",
    *,
    summary: str = "",
    edited: bool = False,
) -> bool:
    """Отправить владельцу черновик ботом РОВНО ДВУМЯ сообщениями:
    1) шапка: «Предложение нового поста» + draft_id + Тема (summary) + статус картинки;
    2) сам пост (HTML-рендер, как уйдёт в канал) с источниками в конце ТОГО ЖЕ сообщения.

    Зачем 2, а не 4: превью шлёт ПЛАТФОРМА (не модель) → модель не перепечатывает пост
    (перепечатки раздували контекст и ломали кириллицу/эмодзи), а раздельные шапка/пост/источник
    (3 сообщения) + отчёт модели (4-е) — это шум и расход. Тема в шапке = summary → модели больше
    незачем слать отдельный отчёт (см. промпты пайплайна).
    Best-effort: False, если личка/токен не настроены или отправка не удалась — тогда модель
    сама показывает пост владельцу (см. owner_notified в ответе тула)."""
    token, chat = settings.tg_bot_token, settings.tg_home_channel
    if not token or not chat:
        return False
    head_lines = [
        "**✏️ Черновик обновлён**" if edited else "**📝 Предложение нового поста**",
        f"**draft_id:** {draft_id}",
    ]
    if (summary or "").strip():
        head_lines.append(f"**Тема:** {summary.strip()}")
    head_lines.append(f"**Картинка:** {'есть' if has_media else 'нет'}")
    head = "\n".join(head_lines)
    # Пост + источники в конце того же сообщения (t.me уже отфильтрованы в _source_urls).
    body_md = text
    if source_urls:
        body_md = text.rstrip() + "\n\n" + "\n".join(f"📎 Источник: {u}" for u in source_urls)

    async def _send(md: str) -> None:  # рендер разметки, как уйдёт в канал; битый HTML → фолбэк plain
        try:
            await tg_bot.send_message(token, chat, tg_bot.md_to_html(md), disable_preview=True)
        except Exception:  # noqa: BLE001
            await tg_bot.send_message(token, chat, md, disable_preview=True, parse_mode=None)

    try:
        await _send(head)
        await _send(body_md)
        return True
    except Exception as e:  # noqa: BLE001 — превью вторично, черновик уже сохранён
        print(f"[draft-notify] не удалось отправить черновик владельцу: {e}")
        return False


def _newest_image(dir_path: str) -> str | None:
    """Самый свежий файл-картинка в каталоге (по mtime). Нет каталога/картинок → None. Чистый I/O — тестируем."""
    import os

    try:
        entries = [
            os.path.join(dir_path, f) for f in os.listdir(dir_path) if f.lower().endswith(_IMG_EXTS)
        ]
    except (FileNotFoundError, NotADirectoryError):
        return None
    files = [p for p in entries if os.path.isfile(p)]
    return max(files, key=os.path.getmtime) if files else None


def _channel_post_url(channel: str, message_id: str) -> str | None:
    """Настоящая ссылка на пост в канале. Приватный супер-канал (-100…) → t.me/c/<id>/<msg>;
    публичный (@name или name) → t.me/<name>/<msg>. Иначе (например числовой id без -100) → None.
    Нужна, чтобы модель НЕ выдумывала URL в отчёте (иначе клеит id к хэндлу источника)."""
    c = (channel or "").strip()
    if c.startswith("-100"):
        return f"https://t.me/c/{c[4:]}/{message_id}"
    if c.startswith("@"):
        return f"https://t.me/{c[1:]}/{message_id}"
    if c and not c.lstrip("-").isdigit():
        return f"https://t.me/{c}/{message_id}"
    return None


def _msg_dict(m) -> dict:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    age_days = None
    if m.received_at is not None:
        ra = m.received_at if m.received_at.tzinfo else m.received_at.replace(tzinfo=timezone.utc)
        age_days = (now - ra).days
    return {
        "id": str(m.id),
        "channel": m.channel_title,
        "channel_key": m.channel_key,
        "source_type": getattr(m, "source_type", "tg"),  # tg | rss
        "title": m.title,
        "text": (m.text or "")[:300],  # обрезаем — не раздуваем контекст модели (важно для лимитов Groq)
        # true → это только превью; ПОЛНЫЙ текст агент берёт тулом read_message(id)
        "text_truncated": len(m.text or "") > 300,
        "url": m.url,
        "has_media": bool(m.media),
        # локальный путь картинки — передай его как аргумент media_path в save_draft/publish (картинка приложится).
        "media_path": _media_path(m.media),
        "received_at": m.received_at.isoformat(),
        "age_days": age_days,          # сколько дней назад пришла новость (0 — сегодня)
        "now": now.isoformat(),        # СЕГОДНЯШНЯЯ дата/время (UTC) — сверяйся с ней, постим только свежее
        "status": m.status,
    }


def _post_meta_dict(p) -> dict:
    """Компактная карточка ОПУБЛИКОВАННОГО поста для памяти агента (recent_posts/find_posts): саммари +
    теги + ссылка + возраст, БЕЗ полного текста (не раздуваем контекст — цель как раз не перечитывать)."""
    from datetime import datetime, timezone

    posted = getattr(p, "posted_at", None)
    age_hours = None
    if posted is not None:
        pa = posted if posted.tzinfo else posted.replace(tzinfo=timezone.utc)
        age_hours = round((datetime.now(timezone.utc) - pa).total_seconds() / 3600, 1)
    return {
        "post_id": str(p.id),
        "status": getattr(p, "status", None),  # draft | posted — черновик на одобрении vs опубликовано
        "title": getattr(p, "title", None),
        "summary": p.summary or "",
        "topics": list(p.topics or []),
        "post_url": _channel_post_url(p.target, p.external_id) if p.external_id else None,
        "posted_at": posted.isoformat() if posted else None,
        "age_hours": age_hours,
    }


def _overlap_warning(p) -> str:
    """Мягкий дедуп-нудж для save_draft/publish: тема пересеклась с недавним постом."""
    url = _channel_post_url(p.target, p.external_id) if p.external_id else None
    tail = f" ({url})" if url else ""
    return f"тема пересекается с недавним постом{tail} — сверься с recent_posts, возможно дубль"


def _post_preview_url(row) -> str | None:
    """telegra.ph-URL картинки-превью поста (пост одним сообщением: картинка сверху + длинный текст)."""
    for item in (getattr(row, "media", None) or []):
        if isinstance(item, dict) and item.get("preview_url"):
            return item["preview_url"]
    return None


def _post_layout(row) -> str:
    """Как устроен опубликованный пост: фото+подпись | фото+текст | текст+превью (картинка сверху) | только текст."""
    if row is None:
        return "unknown"
    if row.photo_external_id is None:
        return "text+preview" if _post_preview_url(row) else "text-only"
    if row.photo_external_id == row.external_id:
        return "photo+caption"
    return "photo+text"


async def _send_to_channel(text: str, media_path: str | None) -> "tg_bot.SentPost":
    """Отправить пост ботом в целевой канал (единый путь: рендер разметки, без обрезки). Возвращает SentPost."""
    from app.telegram.normalize import strip_for_channel
    token, channel = settings.tg_bot_token, settings.tg_target_channel
    return await tg_bot.send_post(token, channel, strip_for_channel(text), media_path=media_path)
