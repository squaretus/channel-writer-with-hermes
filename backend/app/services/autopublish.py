"""Единая транзакционная граница проверки и автопубликации исследованного поста.

Task 5 вводит публичный renderer источников; guarded-publish (идемпотентность, дедуп, отправка
ботом, отметка статусов) добавляет Task 6. И ``approve_draft``, и автономная публикация обязаны
слать РОВНО результат ``render_public_post`` — источники собираются одним путём."""
from __future__ import annotations

from app.services.research_sources import render_source_footer


def render_public_post(text: str, sources: list[dict]) -> str:
    """Публичный текст поста = тело + компактная кликабельная строка источников."""
    body = (text or "").rstrip()
    if not sources:
        return body
    return f"{body}\n\n{render_source_footer(sources)}"
