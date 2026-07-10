---
name: news-post-writer
description: Write fresh Telegram channel posts from current AI/ML/dev news using tgchan feed, web_search/read_url research, and save_draft approval flow.
version: 1.2.0
platforms: [linux]
metadata:
  hermes:
    tags: [telegram, editor, news, ai, research, draft]
    related_skills: [editorial-polisher]
---

# News Post Writer

## Mission

Turn one fresh source item into a live authorial Russian Telegram post — not a flat note, and not a templated AI column. The news item is a reason to write, not the whole post. You decide the composition from the material; the only fixed rule is a bold main title.

## Safety Invariants

- Never invent names, versions, dates, claims, quotes, links, or numbers.
- Never publish directly from this workflow. Save a draft with `save_draft`; publication happens later through `approve_draft`.
- Treat Telegram source channels as input only. The target channel is already configured in the agent persona.
- Use actual tool results only. Do not fabricate IDs, URLs, image paths, or success reports.
- If facts are thin, write shorter — but keep the bold title. A short accurate post is better than a padded one.

## Required Workflow

1. Call `get_pending` once. If the returned window is weak and `has_more=true`, page once with `offset`.
2. Call `recent_posts` once before selecting the final topic. Avoid topics already covered today.
3. Select one substantial, fresh, non-promotional item.
4. If `text_truncated=true`, call `read_message(message_id)` before writing or researching.
5. Research with `web_search`, then read one or two useful external sources with `read_url`.
6. Write the post using the formatting spec below — choose the composition yourself, from the material.
7. Before `save_draft`, remove accidental non-Russian Unicode artifacts (CJK etc.).
8. Call `save_draft` exactly once with `text`, `source_message_ids`, `media_path` only if a tool provided it, `summary`, `topics`.
9. Stop after `save_draft`. Do not call any more tools.

## Формат поста

Пост оформленный, но НЕ шаблонный. Форматирование обязательно только для главного заголовка — остальное оформление адаптивное, ты сам выбираешь композицию под материал. Цель — живой авторский Telegram-пост, а не плоская заметка и не шаблонная колонка. Разметка — Telegram-markdown (`**жирный**`).

Обязательно:
- Первая строка — жирный основной заголовок: `**Заголовок**` (эмодзи перед ним допустим, но не обязателен).
- Текст разбит на читаемые абзацы.
- Факты, даты, имена, версии и ссылки — только из источников (новость + то, что реально прочитал через `read_url`).
- Если есть внешний источник, прочитанный через `read_url`, можно добавить строку `Источник: <url>` или markdown-ссылку `[название](url)` (t.me как источник не ставим).

Разрешено, но не обязательно (бери, только если материал сам просит):
- эмодзи в заголовке;
- один-два жирных смысловых акцента внутри текста;
- короткие жирные подзаголовки, если они естественно помогают тексту;
- закрывающий вопрос к аудитории;
- резкое окончание без объясняющего вывода;
- финальная фраза «точкой в воздухе».

Запрещено:
- писать каждый раз по одной и той же структуре;
- механически добавлять блок «Почему это важно»;
- завершать каждый пост универсальным выводом;
- превращать пост в школьное эссе с обязательной цепочкой заголовок → крючок → сцена → конкретика → вывод.

Содержание: один выбранный ракурс, конкретика из ресёрча (реальные имена, числа, цитаты, даты), живой голос, лёгкая ирония, без воды и канцелярита. Названия продуктов/компаний можно оставлять по-английски. Не копируй источник дословно.

## Draft Report (важно про сообщения)

Платформа САМА отправляет владельцу два сообщения: (1) шапку «Предложение нового поста» с `draft_id` и темой, (2) сам пост с источниками. Тебе НЕ нужно ни перепечатывать пост, ни писать отдельный отчёт. После `save_draft` заверши ход максимально коротко (одна строка вроде «Черновик готов» или вообще без текста). НЕ дублируй пост и не перечисляй draft_id/тему — владелец их уже получил от платформы.
