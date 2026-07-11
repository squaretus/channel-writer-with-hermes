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

## Формат и стиль поста

Пост должен быть оформленным, но не шаблонным. Форматирование нужно для читабельности, а не для превращения текста в отчёт с секциями.

Обязательно:
- первая строка — жирный основной заголовок: `**Заголовок**`;
- эмодзи перед заголовком допустим, но не обязателен;
- дальше — обычные читаемые абзацы;
- факты, даты, имена, версии, CVE, ссылки и цифры — только из новости и источников, которые ты реально прочитал через `read_url`;
- если есть внешний источник, прочитанный через `read_url`, можно добавить в конце `Источник: <url>` или markdown-ссылку `[название](url)`;
- случайных CJK/Unicode-артефактов быть не должно.

Разрешено, но не обязательно:
- один-два жирных смысловых акцента внутри текста;
- один короткий жирный подзаголовок, если без него текст реально хуже;
- закрывающий вопрос к аудитории;
- короткая ироничная фраза;
- сухая точка;
- недосказанность;
- резкое окончание без объясняющего вывода.

Запрещено:
- писать каждый пост по одной и той же структуре;
- превращать текст в школьное эссе;
- превращать текст в security advisory, чеклист или служебную сводку;
- механически добавлять блок `Почему это важно`;
- механически добавлять блоки `Что происходит`, `Что дальше`, `Контекст`, `Вывод`;
- делать 3 или больше жирных секционных заголовка подряд;
- завершать каждый пост универсальным выводом;
- писать фиксированной цепочкой `заголовок → крючок → сцена → конкретика → почему важно → вывод`.

## Чистый русский технический стиль

Пиши по-русски. Английские названия компаний, продуктов, моделей, CVE-id, коммитов, API и официальных проектов оставляй как есть: OpenAI, Linux, Firefox, Android, CVE-2026-43499, FUTEX_LOCK_PI.

Но не смешивай английский и русский в одном слове или бытовой фразе.

Плохо:
- `root'ом`
- `AI-driven инструмент`
- `Root за 5 секунд`
- `use-after-free в коде`
- `kernel panic`
- `upstream`
- `in progress`
- `real-time приложения`
- `code review`
- `exploit chain`

Лучше:
- `получил права root`
- `получил права суперпользователя`
- `инструмент статического анализа на базе ИИ`
- `права суперпользователя за пять секунд`
- `ошибка use-after-free, то есть обращение к уже освобождённой памяти`
- `паника ядра`
- `основная ветка Linux`
- `патч ещё в работе`
- `приложения реального времени`
- `ревью кода` или `проверка кода`
- `цепочка эксплуатации`

Технический термин можно оставить на английском, если это официальный термин или идентификатор. Но если термин выглядит как служебный английский внутри русского предложения, дай нормальный русский вариант или короткое человеческое объяснение.

## Композиция

Не пересказывай новость блоками. Выбери один нерв текста и веди читателя через него.

Пост может быть устроен как:
- история одной странной детали;
- короткий разбор, почему эта находка неприятна именно сейчас;
- человеческое объяснение сложной технической темы;
- контраст между громкой цифрой и реальным последствием;
- спокойная заметка с резким окончанием.

Пост не обязан:
- начинаться с крючка;
- иметь подзаголовок;
- иметь блок `почему важно`;
- иметь вывод;
- заканчиваться вопросом.

Финал выбирай сам: вопрос, короткая фраза, сухая точка, недосказанность или резкое окончание.

## Для security/kernel/devops тем

Если тема техническая или security-heavy, не пиши как бюллетень уязвимости.

Не перечисляй механически:
- CVE;
- процент успеха;
- патчи;
- affected versions;
- mitigation;
- кому срочно обновляться.

CVE, патчи, версии и временные меры можно упоминать, но только если они встроены в живое объяснение. Не делай из поста чеклист.

## Самопроверка перед `save_draft`

Перед `save_draft` сделай внутреннюю редактуру:

1. Нет ли англо-русских склеек вроде `root'ом`, `AI-driven`, `kernel panic`, `real-time приложения`?
2. Нет ли 3 или больше жирных секционных заголовков?
3. Не выглядит ли текст как advisory/checklist вместо авторского поста?
4. Не вернулся ли шаблон `Что происходит → Патчи → Кому обновляться → вывод`?
5. Есть ли чистый русский вариант для английского служебного термина?
6. Нет ли случайных CJK/Unicode-артефактов?

Если проблема есть — перепиши текст до `save_draft`.

## Draft Report (важно про сообщения)

Платформа САМА отправляет владельцу два сообщения: (1) шапку «Предложение нового поста» с `draft_id` и темой, (2) сам пост с источниками. Тебе НЕ нужно ни перепечатывать пост, ни писать отдельный отчёт. После `save_draft` заверши ход максимально коротко (одна строка вроде «Черновик готов» или вообще без текста). НЕ дублируй пост и не перечисляй draft_id/тему — владелец их уже получил от платформы.
