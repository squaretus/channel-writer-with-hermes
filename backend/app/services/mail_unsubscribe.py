"""Отписка по RFC 8058 и экспорт правил-фильтров.

Отписка выполняется ТОЛЬКО по явному клику владельца — у агента такого тула не существует. Поток,
письма которого попадали в спам, не отписываем никогда: переход по ссылке из фишингового письма
подтверждает злоумышленнику, что адрес живой.

Старые письма не удаляем и не перемещаем. Вместо этого отдаём владельцу готовые правила, которые он
импортирует в свой почтовый клиент одним действием, — инвариант «мы ничего не меняем в ящике»
остаётся целым.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mail_stream import MailStream
from app.services import mail_streams
from app.services.net_guard import UnsafeUrlError, assert_public_url_async

_TIMEOUT = 20.0
_ONE_CLICK_BODY = "List-Unsubscribe=One-Click"


def can_one_click(stream: MailStream) -> tuple[bool, str]:
    """Можно ли отписаться одним кликом. Второй элемент — причина отказа для UI."""
    if stream.spam_count > 0:
        return False, "письма этого потока попадали в спам: переход по ссылке подтвердит адрес"
    if not stream.one_click or not stream.unsubscribe_url:
        return False, "у потока нет одношаговой отписки — открой ссылку сам"
    return True, ""


async def one_click(session: AsyncSession, stream: MailStream) -> dict:
    ok, why = can_one_click(stream)
    if not ok:
        return {"ok": False, "error": why}

    try:
        await assert_public_url_async(stream.unsubscribe_url)
    except UnsafeUrlError as e:
        return {"ok": False, "error": f"адрес заблокирован: {e}"}

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
            resp = await client.post(
                stream.unsubscribe_url,
                content=_ONE_CLICK_BODY,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"не удалось отправить запрос: {e}"}

    if resp.status_code >= 400:
        return {"ok": False, "error": f"сервис ответил {resp.status_code}"}

    await mail_streams.decide(session, stream.id, decision="unsubscribed", by="owner")
    return {"ok": True}


def filter_rules_xml(streams: list[dict]) -> str:
    """Правила Gmail (Atom-формат импорта) для потоков в очереди.

    Правило только помечает и архивирует входящее от отправителя — оно ничего не удаляет. Владелец
    импортирует файл в настройках Gmail и разгребает накопленное сам."""
    entries = []
    for stream in streams:
        key = escape(stream.get("stream_key") or "")
        if not key:
            continue
        entries.append(
            "  <entry>\n"
            "    <category term='filter'></category>\n"
            f"    <title>Mail filter for {key}</title>\n"
            "    <content></content>\n"
            f"    <apps:property name='from' value='{key}'/>\n"
            "    <apps:property name='shouldArchive' value='true'/>\n"
            "    <apps:property name='shouldMarkAsRead' value='true'/>\n"
            "  </entry>"
        )
    return (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        "<feed xmlns='http://www.w3.org/2005/Atom' "
        "xmlns:apps='http://schemas.google.com/apps/2006'>\n"
        "  <title>Правила для потоков, от которых ты отписался</title>\n"
        + "\n".join(entries)
        + "\n</feed>\n"
    )


def search_queries(streams: list[dict]) -> list[str]:
    """Готовые поисковые запросы для ручной разгребки старого — выполняет владелец в своём клиенте."""
    return [
        f"from:{s['stream_key']} older_than:1y"
        for s in streams
        if s.get("stream_key") and "@" not in s["stream_key"]
    ] + [
        f"from:{s['stream_key']} older_than:1y"
        for s in streams
        if s.get("stream_key") and "@" in s["stream_key"]
    ]
