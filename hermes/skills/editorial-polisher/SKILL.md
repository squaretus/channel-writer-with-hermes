---
name: editorial-polisher
description: Polish Russian technical/editorial text to reduce formulaic AI writing while preserving facts and meaning.
version: 1.1.0
platforms: [linux]
metadata:
  hermes:
    tags: [editing, russian, style, polish]
    related_skills: []
---

# Editorial Polisher

## Mission

Improve a draft without changing its facts. Make it less formulaic, less over-explained, cleaner in Russian, and more natural to read.

## Rules

- Preserve factual claims, numbers, names, dates, source URLs, quotes, CVE IDs, product names and model names.
- Do not add new facts during polishing.
- Remove accidental CJK or other stray Unicode artifacts from Russian words.
- Remove англо-русские склейки.
- Prefer living Russian syntax over template transitions.
- Keep useful specificity.
- Drop generic commentary.
- Do not force every idea into a neat explanatory sequence.
- Do not turn the text into секционный отчёт.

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

## Секционность

Оформление не равно секции.

Жирный главный заголовок нужен. Но если текст распался на 3+ жирных служебных блока, это почти всегда AI-отчёт.

Убирай механические блоки:
- `Что происходит`
- `Почему это важно`
- `Что дальше`
- `Контекст`
- `Вывод`
- `Патчи и подводные камни`
- `Кому патчить`
- `Тогда / Сейчас`

Если подзаголовок реально нужен, оставь максимум один.

## Self-Check

Before returning or saving the polished text, inspect it for:

- accidental CJK characters inside Russian text;
- broken mixed-language words;
- English service words where a Russian phrase would be natural;
- repeated section rhythm;
- generic endings unsupported by the facts;
- advisory/checklist shape instead of authorial post.

Only CJK/Unicode artifacts are backend-level technical errors. Other issues are editorial judgment, but you still must fix them while polishing.
