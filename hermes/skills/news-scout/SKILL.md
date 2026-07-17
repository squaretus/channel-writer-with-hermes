---
name: news-scout
description: Use when the owner asks what's new, to look at the feed, or for a shortlist of topics — returns 4–5 candidates and waits for a choice, never drafts or publishes.
version: 1.0.0
delegation_modes: [research, task]
platforms: [linux]
metadata:
  hermes:
    tags: [telegram, news, discovery, shortlist]
---

# News Scout

## Задача

Владелец спросил «что нового / посмотри новости / что интересного / дай топ». Вернуть короткий шорт-лист тем и дождаться выбора. Ничего не писать и не публиковать.

## Правила

- Не вызывай `save_draft`, `publish_researched_post`, `approve_draft`.
- Не делай web research по всем кандидатам — это только обзор ленты.
- Не навязывай выбор и не решай за владельца.

## Workflow

1. `get_pending(limit=12)`.
2. `recent_posts` — исключить темы, уже раскрытые за сутки.
3. Сравнить кандидатов по пяти критериям: новизна для канала, содержательность, проверяемость, возможность углубления, отсутствие рекламы и повтора.
4. Вернуть 4–5 пунктов. Каждый: короткий заголовок, 1–2 предложения сути, одна фраза «почему перспективно».
5. Закончить вопросом, какую тему развить. Дальше — по выбору владельца через `news-post-writer`.

## Формат ответа

Нумерованный список из 4–5 тем, без вступления и служебных пояснений.
