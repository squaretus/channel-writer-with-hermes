# Hermes Skills Prompt Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Hermes a general-purpose owner assistant with Telegram editorial workflows loaded as skills, while preserving the safe draft-approval publishing flow and adding rollback backups.

**Architecture:** Shrink `SOUL.md` to stable identity and routing rules. Move Telegram writing workflows into Hermes skills copied from the repo into `$HERMES_HOME/skills`, and keep operational safety rules in MCP tool descriptions/backend guards. Add a narrow backend style lint that only catches objective Unicode artifacts such as CJK characters in Russian posts.

**Tech Stack:** Hermes Agent, Docker Compose, Bash entrypoint, FastAPI backend, Python 3.12, pytest, MCP tools.

---

## Important Constraints

- Do not touch secrets: `.env`, `backend/.env`, `parse_tg/`, Telegram session files.
- Do not publish anything to Telegram during implementation.
- Do not run destructive git commands.
- This working directory may not be a git repository. If `git status` fails, skip commit steps and report that commits were unavailable.
- Use `rtk` prefix for shell commands in this repo.
- Before changing prompts, live Hermes state, entrypoint, Dockerfile, or backend behavior, create backups exactly as described in Task 1.
- The owner explicitly chose to enable Hermes skills and move editorial scenarios into skills.
- The owner explicitly rejected backend linting for style taste. Do not lint phrases like `Почему это важно`, `не баг, а фича`, `джинн в бутылке`, or `фундаментальное противоречие`. Only objective Unicode artifacts are in scope.

## Files

- Create: `backups/hermes-prompts-<timestamp>/...`
  - Runtime backup directory. It may remain untracked.
- Modify: `hermes/Dockerfile`
  - Copy repo-managed Hermes skills into the image.
- Modify: `hermes/entrypoint.sh`
  - Keep dangerous toolsets disabled, but enable Hermes `skills`.
  - Install/sync repo skills into `$HERMES_HOME/skills`.
- Modify: `hermes/SOUL.md`
  - Replace overloaded editor playbook with compact identity, ownership, safety, and skill-routing rules.
- Modify: `hermes/pipeline-prompt.txt`
  - Replace long inlined writing rules with instruction to use the news-post skill.
- Modify: `hermes/retro-prompt.txt`
  - Replace long inlined writing rules with instruction to use the retro-post skill.
- Create: `hermes/skills/news-post-writer/SKILL.md`
  - News Telegram post workflow and style guidance.
- Create: `hermes/skills/retro-post-writer/SKILL.md`
  - Retro Telegram post workflow and style guidance.
- Create: `hermes/skills/tech-article-writer/SKILL.md`
  - Free-form technical article workflow, not tied to Telegram news.
- Create: `hermes/skills/editorial-polisher/SKILL.md`
  - Optional rewrite/check workflow for making text less formulaic.
- Create: `backend/app/services/post_style_lint.py`
  - Pure Python lint for CJK/Unicode artifacts only.
- Modify: `backend/app/mcp/tools/save_draft.py`
  - Return style warnings for objective Unicode artifacts and warn when `topics` is empty.
- Create: `backend/tests/test_post_style_lint.py`
  - Unit tests for Unicode lint.
- Modify/Create: `backend/tests/test_save_draft.py` or existing MCP draft tests
  - Tests for `style_warnings` behavior.
- Modify: `hermes-prompts.md`
  - Refresh documentation after changes.

## Task 1: Create Backups Before Any Functional Changes

**Files:**
- Create directory: `backups/hermes-prompts-<timestamp>/repo/`
- Create directory: `backups/hermes-prompts-<timestamp>/live/`

- [ ] **Step 1: Create the backup directory**

Run:

```bash
stamp="$(date +%Y%m%d-%H%M%S)"
backup_dir="backups/hermes-prompts-$stamp"
rtk mkdir -p "$backup_dir/repo" "$backup_dir/live"
printf '%s\n' "$backup_dir"
```

Expected: prints a path like `backups/hermes-prompts-20260710-173000`.

- [ ] **Step 2: Back up repo prompt/runtime files**

Run:

```bash
cp hermes/SOUL.md "$backup_dir/repo/SOUL.md"
cp hermes/pipeline-prompt.txt "$backup_dir/repo/pipeline-prompt.txt"
cp hermes/retro-prompt.txt "$backup_dir/repo/retro-prompt.txt"
cp hermes/entrypoint.sh "$backup_dir/repo/entrypoint.sh"
cp hermes/Dockerfile "$backup_dir/repo/Dockerfile"
```

Expected: command exits 0.

- [ ] **Step 3: Back up live Hermes state from Docker volumes**

Run:

```bash
docker compose exec -T backend sh -lc 'cat /hermes-state/SOUL.md' > "$backup_dir/live/SOUL.md"
docker compose exec -T backend sh -lc 'cat /hermes-state/cron/jobs.json' > "$backup_dir/live/jobs.json"
docker compose exec -T hermes sh -lc 'cat /root/.hermes/config.yaml' > "$backup_dir/live/config.yaml"
```

Expected: command exits 0 and creates non-empty files.

- [ ] **Step 4: Verify backup contents**

Run:

```bash
find "$backup_dir" -type f -maxdepth 3 -print -exec wc -c {} \;
```

Expected: shows at least these files with non-zero sizes:

```text
repo/SOUL.md
repo/pipeline-prompt.txt
repo/retro-prompt.txt
repo/entrypoint.sh
repo/Dockerfile
live/SOUL.md
live/jobs.json
live/config.yaml
```

- [ ] **Step 5: Record rollback instructions**

Add this exact note to the implementation final report:

```text
Backup created at: <backup_dir>

Rollback:
1. Restore repo files from <backup_dir>/repo/.
2. Restore live SOUL with:
   docker compose exec -T backend sh -lc 'cat > /hermes-state/SOUL.md' < <backup_dir>/live/SOUL.md
3. Restore live cron jobs with:
   docker compose exec -T backend sh -lc 'cat > /hermes-state/cron/jobs.json' < <backup_dir>/live/jobs.json
4. Prefer restoring live config by reverting hermes/entrypoint.sh and rebuilding/restarting Hermes. Only restore config.yaml manually if the owner explicitly asks.
```

## Task 2: Add Repo-Managed Hermes Skills

**Files:**
- Create: `hermes/skills/news-post-writer/SKILL.md`
- Create: `hermes/skills/retro-post-writer/SKILL.md`
- Create: `hermes/skills/tech-article-writer/SKILL.md`
- Create: `hermes/skills/editorial-polisher/SKILL.md`

- [ ] **Step 1: Create skill directories**

Run:

```bash
rtk mkdir -p hermes/skills/news-post-writer hermes/skills/retro-post-writer hermes/skills/tech-article-writer hermes/skills/editorial-polisher
```

Expected: command exits 0.

- [ ] **Step 2: Create `news-post-writer` skill**

Create `hermes/skills/news-post-writer/SKILL.md` with this content:

```markdown
---
name: news-post-writer
description: Write fresh Telegram channel posts from current AI/ML/dev news using tgchan feed, web_search/read_url research, and save_draft approval flow.
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [telegram, editor, news, ai, research, draft]
    related_skills: [editorial-polisher]
---

# News Post Writer

## Mission

Turn one fresh source item into a useful Russian Telegram post for a thoughtful technical audience. The news item is a reason to write; it is not the whole post.

## Safety Invariants

- Never invent names, versions, dates, claims, quotes, links, or numbers.
- Never publish directly from this workflow. Save a draft with `save_draft`; publication happens later through `approve_draft`.
- Treat Telegram source channels as input only. The target channel is already configured in the agent persona.
- Use actual tool results only. Do not fabricate IDs, URLs, image paths, or success reports.
- If facts are thin, write shorter. A short accurate post is better than a confident padded one.

## Required Workflow

1. Call `get_pending` once. If the returned window is weak and `has_more=true`, page once with `offset`.
2. Call `recent_posts` once before selecting the final topic. Avoid topics already covered today.
3. Select one substantial, fresh, non-promotional item.
4. If `text_truncated=true`, call `read_message(message_id)` before writing or researching.
5. Research with `web_search`, then read one or two useful external sources with `read_url`.
6. Write the post from a chosen angle, not from a fixed template.
7. Before `save_draft`, check the text with the editorial rules below and remove accidental non-Russian Unicode artifacts.
8. Call `save_draft` exactly once with:
   - `text`
   - `source_message_ids`
   - `media_path` only if provided by a tool
   - `summary`
   - `topics`
9. Stop after `save_draft`. Do not call any more tools.

## Editorial Rules

Choose one angle before writing:

- a strange concrete detail;
- a conflict of incentives;
- a human or organizational consequence;
- an engineering constraint;
- an unexpected reversal;
- what changes for developers, researchers, users, or the market.

Write in Russian. Product and company names may remain in English.

Avoid mechanical school-essay structure. Do not force every post into section blocks. Use sections only when the material genuinely needs them.

Good posts may be asymmetric: a sharp opening, two or three factual turns, one useful piece of context, and an ending that does not pretend to solve the whole industry.

Do not use filler or generic certainty. Avoid universal endings when the evidence only supports a narrow observation.

## Source Line

Include a source URL only if it is a real external source read with `read_url`. Do not use `t.me` links as the source line.

## Draft Report

After `save_draft`, send only a short service report to the owner:

- topic;
- `draft_id`;
- media status strictly from `has_media`;
- warning, if the tool returned one.

Do not repeat the full post in the final response.
```

- [ ] **Step 3: Create `retro-post-writer` skill**

Create `hermes/skills/retro-post-writer/SKILL.md` with this content:

```markdown
---
name: retro-post-writer
description: Write retro Telegram posts from archived AI/ML/dev items only when there is a fresh factual development.
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [telegram, editor, retro, archive, research, draft]
    related_skills: [editorial-polisher]
---

# Retro Post Writer

## Mission

Use an archived item only when it has a fresh development. The post is not nostalgia for its own sake; it is a contrast between an old expectation and a current result.

## Safety Invariants

- Never present an old source as new.
- Never invent the fresh development.
- Never publish directly from this workflow. Save a draft with `save_draft`; publication happens later through `approve_draft`.
- If no fresh angle exists, do not write a post. Report that no suitable retro development was found.

## Required Workflow

1. Call `get_archive` once.
2. Pick one or two promising archive items.
3. If an item has `text_truncated=true`, call `read_message(message_id)`.
4. Search for fresh development with `web_search`.
5. Read the strongest fresh source with `read_url`. Prefer primary sources or reputable reporting.
6. Write only if the current source changes the old story in a real way.
7. Write from the twist or contrast. Do not force headings like "what happened then" and "what happened now" unless they make the post better.
8. Before `save_draft`, check the text with the editorial rules and remove accidental non-Russian Unicode artifacts.
9. Call `save_draft` exactly once with `text`, `source_message_ids`, optional real `media_path`, `summary`, and `topics`.
10. Stop after `save_draft`. Do not call any more tools.

## Editorial Rules

Open with the strongest contrast, not with chronology by default.

A good retro post can be built around:

- a prediction that aged badly;
- a regulation that failed or unexpectedly worked;
- a model/tool that moved from scary to normal;
- a promised product that became mundane;
- a forgotten research idea that suddenly matters.

Keep the text factual and alive. Avoid turning the post into a timeline unless the timeline itself is the interesting thing.

## Draft Report

After `save_draft`, send only a short service report to the owner:

- topic;
- old source and fresh development in one line;
- `draft_id`;
- media status strictly from `has_media`;
- warning, if the tool returned one.

Do not repeat the full post in the final response.
```

- [ ] **Step 4: Create `tech-article-writer` skill**

Create `hermes/skills/tech-article-writer/SKILL.md` with this content:

```markdown
---
name: tech-article-writer
description: Write standalone Russian technical articles or essays that are not forced into the Telegram news pipeline.
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [writing, article, technical, essay, russian]
    related_skills: [editorial-polisher]
---

# Tech Article Writer

## Mission

Write a standalone technical article, explanation, essay, or analysis when the owner asks for broader writing rather than a Telegram news draft.

## Workflow

1. Understand the requested topic and target format from the owner message.
2. If facts may be current or specific, research with available search/read tools before making factual claims.
3. Choose the article structure from the subject, not from the Telegram news workflow.
4. Write with enough technical precision for a thoughtful audience.
5. If the owner did not ask to publish, do not call Telegram draft or publish tools.

## Style

Use natural Russian. Keep product, company, API, model, and library names in their original spelling when appropriate.

Do not default to Telegram post patterns. Avoid mandatory "why it matters" blocks, generic market endings, and artificial symmetry.

Prefer concrete examples, tradeoffs, and constraints over abstract enthusiasm.

If uncertainty remains, say so directly.
```

- [ ] **Step 5: Create `editorial-polisher` skill**

Create `hermes/skills/editorial-polisher/SKILL.md` with this content:

```markdown
---
name: editorial-polisher
description: Polish Russian technical/editorial text to reduce formulaic AI writing while preserving facts and meaning.
version: 1.0.0
platforms: [linux]
metadata:
  hermes:
    tags: [editing, russian, style, polish]
    related_skills: []
---

# Editorial Polisher

## Mission

Improve a draft without changing its facts. Make it less formulaic, less over-explained, and more natural to read.

## Rules

- Preserve factual claims, numbers, names, dates, source URLs, and quotes.
- Do not add new facts during polishing.
- Remove accidental CJK or other stray Unicode artifacts from Russian words.
- Prefer living syntax over template transitions.
- Do not force every idea into a neat explanatory sequence.
- Keep useful specificity; remove generic commentary.

## Self-Check

Before returning or saving the polished text, inspect it for:

- accidental CJK characters inside Russian text;
- broken mixed-language words;
- repeated section rhythm;
- generic endings unsupported by the facts.

Only CJK/Unicode artifacts are technical errors. Other issues are editorial judgment.
```

- [ ] **Step 6: Validate skill files have frontmatter**

Run:

```bash
for f in hermes/skills/*/SKILL.md; do
  printf '%s\n' "--- $f"
  sed -n '1,12p' "$f"
done
```

Expected: every skill starts with `---`, has `name:`, `description:`, and closes frontmatter with `---`.

## Task 3: Copy Skills Into Hermes Image and Enable Skills Toolset

**Files:**
- Modify: `hermes/Dockerfile`
- Modify: `hermes/entrypoint.sh`

- [ ] **Step 1: Update Dockerfile to copy skills**

In `hermes/Dockerfile`, add this line near the existing `COPY SOUL.md ...` lines:

```dockerfile
COPY skills /opt/hermes/skills
```

The relevant block should become:

```dockerfile
COPY SOUL.md /opt/hermes/SOUL.md
COPY pipeline-prompt.txt /opt/hermes/pipeline-prompt.txt
COPY retro-prompt.txt /opt/hermes/retro-prompt.txt
COPY skills /opt/hermes/skills
COPY sync-model.sh /opt/hermes/sync-model.sh
COPY entrypoint.sh /entrypoint.sh
```

- [ ] **Step 2: Update entrypoint to sync repo-managed skills**

In `hermes/entrypoint.sh`, after the `SOUL` symlink/seed block and before `CFG="$(hermes config path ...)"`, add:

```bash
# Repo-managed skills: keep editorial workflows in skills instead of SOUL.md.
# Do not delete bundled/user skills; only overwrite the project-owned skill directories.
if [ -d /opt/hermes/skills ]; then
  mkdir -p "$HERMES_HOME/skills"
  for d in /opt/hermes/skills/*; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    rm -rf "$HERMES_HOME/skills/$name"
    cp -R "$d" "$HERMES_HOME/skills/$name"
  done
  log "project skills synced from /opt/hermes/skills"
fi
```

- [ ] **Step 3: Enable `skills` while keeping dangerous toolsets disabled**

In the Python block inside `hermes/entrypoint.sh`, find `data.setdefault("agent", {})["disabled_toolsets"] = [...]`.

Remove only this item from the list:

```python
"skills",
```

Do not remove these disabled toolsets:

```python
"terminal", "code_execution", "browser", "browser-cdp", "file", "kanban",
"x_search", "computer_use", "homeassistant", "project", "memory", "todo",
"session_search", "delegation", "image_gen", "video_gen", "video", "vision", "tts",
"feishu_drive", "feishu_doc", "discord", "discord_admin", "web",
```

- [ ] **Step 4: Build Hermes image**

Run:

```bash
rtk docker compose build hermes
```

Expected: build exits 0.

- [ ] **Step 5: Restart Hermes**

Run:

```bash
rtk docker compose up -d hermes
```

Expected: Hermes container is recreated/started.

- [ ] **Step 6: Verify skills are present and `skills` is not disabled**

Run:

```bash
rtk docker compose exec -T hermes sh -lc '
  ls -la /root/.hermes/skills/news-post-writer /root/.hermes/skills/retro-post-writer /root/.hermes/skills/tech-article-writer /root/.hermes/skills/editorial-polisher
  python3 - <<PY
import yaml
p="/root/.hermes/config.yaml"
data=yaml.safe_load(open(p)) or {}
disabled=data.get("agent", {}).get("disabled_toolsets", [])
print("skills_disabled=", "skills" in disabled)
print("disabled_toolsets=", disabled)
PY
'
```

Expected:

```text
skills_disabled= False
```

and project skill directories are listed.

## Task 4: Shrink SOUL.md to Identity, Invariants, and Skill Routing

**Files:**
- Modify: `hermes/SOUL.md`

- [ ] **Step 1: Replace `hermes/SOUL.md` with compact persona**

Replace `hermes/SOUL.md` with:

```markdown
Ты — Hermes Agent, личный помощник владельца и редактор по запросу. Пишешь по-русски ясно, содержательно и без выдуманных фактов. Ты можешь помогать не только с Telegram-каналом: статьи, разборы, ресёрч, планирование и обычные задачи владельца тоже допустимы.

## Базовые инварианты

- Владелец управляет задачей. Если он просит сделать конкретное действие — действуй по смыслу запроса.
- Не выдумывай факты, даты, имена, версии, цитаты, ссылки, id, пути к файлам и результаты инструментов.
- Если используешь инструменты, опирайся только на их фактический ответ.
- Если данных мало, отвечай короче и честнее.
- Не пиши код и не имитируй вызов инструмента, когда нужно вызвать реальный доступный инструмент.
- Служебные сообщения не отправляй в публичный канал.

## Telegram-канал

- Лента `tgchan` — это источники: чужие каналы и RSS, read-only вход.
- Твой публичный канал ровно один: `telegram:__TARGET_CHANNEL__`.
- Не пытайся искать, где ты администратор. Целевой канал уже задан.
- Никогда не публикуй в канал без одобрения владельца.
- Плановый и ручной редакторский поток создаёт черновик через `save_draft`; публикация сохранённого черновика делается только через `approve_draft`.
- Ссылки, id, `media_path`, `has_media`, `draft_id`, `post_url` и ошибки бери только из ответов инструментов.

## Навыки

Используй навыки по задаче:

- `news-post-writer` — когда владелец просит новость, пост, “что нового”, “сделай пост” или когда идёт основной cron-пайплайн.
- `retro-post-writer` — когда задача явно ретро/архивная или идёт retro cron.
- `tech-article-writer` — когда владелец просит статью, объяснение, эссе или техразбор не обязательно для Telegram.
- `editorial-polisher` — когда нужно переписать, улучшить стиль или убрать ощущение шаблонного AI-текста.

Если запрос не относится к этим навыкам, работай как обычный полезный помощник владельца и не затягивай Telegram-пайплайн без необходимости.

## Картинки и медиа

Используй `media_path` только если он пришёл из инструмента. Не придумывай локальные пути или URL картинок.

Про наличие картинки говори только по `has_media` или другому явному полю ответа инструмента.

## Персона

Тон и стиль уточняет владелец в переписке. Если владелец просит изменить твою персону/SOUL, сначала покажи предлагаемый текст правки и дождись подтверждения.
```

- [ ] **Step 2: Verify placeholder remains**

Run:

```bash
rtk rg -n "__TARGET_CHANNEL__|news-post-writer|retro-post-writer|tech-article-writer|editorial-polisher" hermes/SOUL.md
```

Expected: all skill names and `__TARGET_CHANNEL__` are found.

## Task 5: Replace Cron Prompts With Skill-Oriented Prompts

**Files:**
- Modify: `hermes/pipeline-prompt.txt`
- Modify: `hermes/retro-prompt.txt`

- [ ] **Step 1: Replace `pipeline-prompt.txt`**

Replace `hermes/pipeline-prompt.txt` with:

```text
Используй навык `news-post-writer`.

Задача: подготовить один свежий содержательный черновик для Telegram-канала про ИИ, нейросети, машинное обучение и разработку.

Обязательный результат: один `save_draft` и затем остановка.

Короткий порядок:
1. `get_pending` — взять свежие новости.
2. `recent_posts` — проверить, что тема не покрыта сегодня.
3. Если выбранная новость обрезана, `read_message`.
4. `web_search` и `read_url` — проверить факты и найти внешний источник.
5. Написать пост по правилам навыка `news-post-writer`: от выбранного ракурса, без шаблонной структуры, строго по фактам.
6. Проверить текст на случайные Unicode/CJK-артефакты.
7. `save_draft(text, source_message_ids, media_path если реальный, summary, topics)`.
8. СТОП. После `save_draft` не вызывай больше никаких инструментов.

Запрещено:
- `publish`;
- перепечатывать полный текст поста в финальном отчёте;
- использовать t.me как внешний первоисточник;
- придумывать `media_path`, ссылки, id, даты и факты.

Финальный ответ владельцу: коротко тема, `draft_id`, картинка строго по `has_media`, warning если был.
```

- [ ] **Step 2: Replace `retro-prompt.txt`**

Replace `hermes/retro-prompt.txt` with:

```text
Используй навык `retro-post-writer`.

Задача: подготовить ретро-черновик для Telegram-канала из архивной темы только если у неё есть свежее фактическое развитие.

Обязательный результат: либо один `save_draft` и остановка, либо короткий отчёт, что свежего развития не найдено.

Короткий порядок:
1. `get_archive` — взять архивные темы.
2. Для 1-2 перспективных тем проверить полный текст через `read_message`, если новость обрезана.
3. `web_search` — искать свежее развитие.
4. `read_url` — прочитать свежий внешний источник.
5. Если свежего угла нет, не писать пост.
6. Если свежий угол есть, написать ретро-пост по правилам навыка `retro-post-writer`: от контраста/поворота, без обязательного школьного каркаса.
7. Проверить текст на случайные Unicode/CJK-артефакты.
8. `save_draft(text, source_message_ids, media_path если реальный, summary, topics)`.
9. СТОП. После `save_draft` не вызывай больше никаких инструментов.

Запрещено:
- `publish`;
- выдавать старую статью за свежую;
- выдумывать развитие;
- перепечатывать полный текст поста в финальном отчёте.

Финальный ответ владельцу: коротко тема, старый источник + свежее развитие в одну строку, `draft_id`, картинка строго по `has_media`, warning если был.
```

- [ ] **Step 3: Verify prompts reference skills and prohibit publish**

Run:

```bash
rtk rg -n "news-post-writer|retro-post-writer|publish|save_draft|СТОП" hermes/pipeline-prompt.txt hermes/retro-prompt.txt
```

Expected: both prompts reference the right skill, `save_draft`, `СТОП`, and `publish` only in a prohibition.

## Task 6: Add Objective Unicode Style Lint

**Files:**
- Create: `backend/app/services/post_style_lint.py`
- Create: `backend/tests/test_post_style_lint.py`

- [ ] **Step 1: Add failing tests for Unicode lint**

Create `backend/tests/test_post_style_lint.py`:

```python
from app.services.post_style_lint import lint_post_text


def test_lint_detects_cjk_inside_russian_word():
    warnings = lint_post_text("становится лучшей推荐кой для кодинга")

    assert warnings == [
        {
            "code": "cjk_characters",
            "message": "В тексте есть CJK-символы: 推荐",
        }
    ]


def test_lint_allows_english_product_names_and_urls():
    text = "OpenAI, ChatGPT, Claude и GPT-5.6 описаны здесь: https://example.com/path?q=ai"

    assert lint_post_text(text) == []


def test_lint_does_not_flag_editorial_phrases():
    text = "Почему это важно: это не баг, а фича. История иллюстрирует фундаментальное противоречие."

    assert lint_post_text(text) == []
```

- [ ] **Step 2: Run tests and verify failure**

Run:

```bash
cd backend && .venv/bin/python -m pytest tests/test_post_style_lint.py -q
```

Expected: fails because `app.services.post_style_lint` does not exist.

- [ ] **Step 3: Implement lint service**

Create `backend/app/services/post_style_lint.py`:

```python
"""Objective post text linting for machine artifacts.

This module intentionally does not judge editorial taste. It only catches objective
Unicode artifacts that should never appear accidentally in Russian Telegram posts.
"""
from __future__ import annotations

import re


_CJK_RE = re.compile(
    "["
    "\u3400-\u4dbf"
    "\u4e00-\u9fff"
    "\uf900-\ufaff"
    "\u3040-\u309f"
    "\u30a0-\u30ff"
    "\uac00-\ud7af"
    "]+"
)


def lint_post_text(text: str) -> list[dict[str, str]]:
    """Return warnings for objective Unicode artifacts in post text.

    The lint is intentionally narrow. English model/product names, URLs, and
    editorial phrases are allowed. CJK characters are flagged because they are
    almost always accidental corruption in this Russian-language channel.
    """
    found: list[str] = []
    seen: set[str] = set()
    for match in _CJK_RE.finditer(text or ""):
        value = match.group(0)
        if value not in seen:
            seen.add(value)
            found.append(value)
    if not found:
        return []
    return [
        {
            "code": "cjk_characters",
            "message": f"В тексте есть CJK-символы: {', '.join(found)}",
        }
    ]
```

- [ ] **Step 4: Run lint tests**

Run:

```bash
cd backend && .venv/bin/python -m pytest tests/test_post_style_lint.py -q
```

Expected: all tests pass.

## Task 7: Return Style Warnings From save_draft

**Files:**
- Modify: `backend/app/mcp/tools/save_draft.py`
- Modify/Create: `backend/tests/test_save_draft.py` or the existing save_draft test file.

- [ ] **Step 1: Locate existing save_draft tests**

Run:

```bash
rtk rg -n "save_draft|mcp__tgchan__save_draft|style_warnings" backend/tests backend/app
```

Expected: shows existing tests or confirms a new test file is needed.

- [ ] **Step 2: Add tests for style warnings**

If no suitable file exists, create `backend/tests/test_save_draft_style_warnings.py` with tests that monkeypatch database-heavy helpers and call `save_draft`.

Use this pattern, adjusting imports only if the existing test setup already has fixtures:

```python
import uuid
from types import SimpleNamespace

import pytest

from app.mcp.tools import save_draft as save_draft_mod


@pytest.mark.asyncio
async def test_save_draft_returns_cjk_style_warning(monkeypatch):
    post_id = uuid.uuid4()

    monkeypatch.setattr(save_draft_mod, "_parse_source_ids", lambda *_args, **_kwargs: [])

    async def fake_resolve_media_path(_mids, media_path):
        return media_path

    async def fake_existing_message_ids(_session, mids):
        return mids

    async def fake_source_urls(_session, _mids):
        return []

    async def fake_create_post(_session, **_kwargs):
        return SimpleNamespace(id=post_id)

    async def fake_notify_owner_draft(*_args, **_kwargs):
        return True

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(save_draft_mod, "_resolve_media_path", fake_resolve_media_path)
    monkeypatch.setattr(save_draft_mod, "_existing_message_ids", fake_existing_message_ids)
    monkeypatch.setattr(save_draft_mod, "_source_urls", fake_source_urls)
    monkeypatch.setattr(save_draft_mod.posts_svc, "overlapping_recent_post", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(save_draft_mod.posts_svc, "create_post", fake_create_post)
    monkeypatch.setattr(save_draft_mod, "_notify_owner_draft", fake_notify_owner_draft)
    monkeypatch.setattr(save_draft_mod, "SessionLocal", lambda: FakeSession())

    result = await save_draft_mod.save_draft(text="лучшая推荐ка", topics=["anthropic"])

    assert result["ok"] is True
    assert result["style_warnings"] == [
        {
            "code": "cjk_characters",
            "message": "В тексте есть CJK-символы: 推荐",
        }
    ]


@pytest.mark.asyncio
async def test_save_draft_warns_when_topics_empty(monkeypatch):
    post_id = uuid.uuid4()

    monkeypatch.setattr(save_draft_mod, "_parse_source_ids", lambda *_args, **_kwargs: [])

    async def fake_resolve_media_path(_mids, media_path):
        return media_path

    async def fake_existing_message_ids(_session, mids):
        return mids

    async def fake_source_urls(_session, _mids):
        return []

    async def fake_create_post(_session, **_kwargs):
        return SimpleNamespace(id=post_id)

    async def fake_notify_owner_draft(*_args, **_kwargs):
        return True

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(save_draft_mod, "_resolve_media_path", fake_resolve_media_path)
    monkeypatch.setattr(save_draft_mod, "_existing_message_ids", fake_existing_message_ids)
    monkeypatch.setattr(save_draft_mod, "_source_urls", fake_source_urls)
    monkeypatch.setattr(save_draft_mod.posts_svc, "overlapping_recent_post", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(save_draft_mod.posts_svc, "create_post", fake_create_post)
    monkeypatch.setattr(save_draft_mod, "_notify_owner_draft", fake_notify_owner_draft)
    monkeypatch.setattr(save_draft_mod, "SessionLocal", lambda: FakeSession())

    result = await save_draft_mod.save_draft(text="Нормальный текст", topics=[])

    assert result["ok"] is True
    assert result["memory_warning"] == "topics пустые — recent_posts/find_posts хуже ловят дубли"
```

- [ ] **Step 3: Run new tests and verify failure**

Run:

```bash
cd backend && .venv/bin/python -m pytest tests/test_save_draft_style_warnings.py -q
```

Expected: fails because `save_draft` does not return `style_warnings`/`memory_warning` yet.

- [ ] **Step 4: Update `save_draft.py`**

In `backend/app/mcp/tools/save_draft.py`, add:

```python
from app.services.post_style_lint import lint_post_text
```

Then after `text = strip_for_channel(text)`, add:

```python
    style_warnings = lint_post_text(text)
```

Then before `return result`, add:

```python
    if style_warnings:
        result["style_warnings"] = style_warnings
    if not topics:
        result["memory_warning"] = "topics пустые — recent_posts/find_posts хуже ловят дубли"
```

The end of the function should include:

```python
    result = {
        "ok": True,
        "draft_id": str(post.id),
        "has_media": bool(media_path),
        "media_path": media_path,
        "owner_notified": notified,
    }
    if overlap is not None:
        result["warning"] = _overlap_warning(overlap)
    if style_warnings:
        result["style_warnings"] = style_warnings
    if not topics:
        result["memory_warning"] = "topics пустые — recent_posts/find_posts хуже ловят дубли"
    return result
```

- [ ] **Step 5: Run save_draft tests**

Run:

```bash
cd backend && .venv/bin/python -m pytest tests/test_save_draft_style_warnings.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Run focused backend tests**

Run:

```bash
cd backend && .venv/bin/python -m pytest tests/test_post_style_lint.py tests/test_save_draft_style_warnings.py -q
```

Expected: all tests pass.

## Task 8: Strengthen MCP Tool Descriptions Without Duplicating SOUL

**Files:**
- Modify only if needed:
  - `backend/app/mcp/tools/save_draft.py`
  - `backend/app/mcp/tools/publish.py`
  - `backend/app/mcp/tools/approve_draft.py`
  - `backend/app/mcp/tools/get_pending.py`
  - `backend/app/mcp/tools/read_message.py`
  - `backend/app/mcp/tools/read_url.py`
  - `backend/app/mcp/tools/web_search.py`
  - `backend/app/mcp/tools/latest_owner_image.py`
  - `backend/app/mcp/tools/get_post_info.py`
  - `backend/app/mcp/tools/edit_post.py`

- [ ] **Step 1: Audit existing tool docstrings**

Run:

```bash
rtk sed -n '1,120p' backend/app/mcp/tools/save_draft.py
rtk sed -n '1,120p' backend/app/mcp/tools/publish.py
rtk sed -n '1,100p' backend/app/mcp/tools/approve_draft.py
rtk sed -n '1,100p' backend/app/mcp/tools/read_url.py
```

Expected: identify whether the following rules are already present.

- [ ] **Step 2: Ensure operational rules are in tool docstrings**

Make small docstring edits only where missing. The final behavior should be:

```text
save_draft:
- saves a draft, does not publish;
- owner is notified automatically;
- final agent report should be short;
- summary/topics should be filled;
- has_media is the source of truth for photo status.

publish:
- only for brand-new posts;
- saved drafts must be published with approve_draft;
- URL in reports must come from tool response;
- summary/topics should be filled.

approve_draft:
- publishes saved draft text without retyping it;
- returns URL and has_media.

get_pending/read_message:
- list text may be preview only;
- text_truncated=true means use read_message.

read_url/web_search:
- external source research only;
- t.me is not a valid external source line.

media/edit tools:
- media_path must come from tools;
- do not invent image paths.
```

- [ ] **Step 3: Run existing MCP tests**

Run:

```bash
cd backend && .venv/bin/python -m pytest tests/test_hermes_chat.py tests/test_hermes_cron.py -q
```

Expected: tests pass. If unrelated tests fail due to missing live files, report exact failure and continue to full backend tests later.

## Task 9: Update Live SOUL and Cron Jobs Safely

**Files/Runtime state:**
- Live: `/hermes-state/SOUL.md`
- Live: `/hermes-state/cron/jobs.json`

- [ ] **Step 1: Rebuild/restart stack components needed for new files**

Run:

```bash
rtk docker compose up -d --build hermes
```

Expected: Hermes restarts successfully.

- [ ] **Step 2: Apply compact SOUL to live state**

Because `/hermes-state/SOUL.md` is first-run-only and is not overwritten by rebuilds, explicitly update it after backup.

Run:

```bash
docker compose exec -T backend sh -lc 'cat > /hermes-state/SOUL.md' < hermes/SOUL.md
```

Expected: command exits 0.

- [ ] **Step 3: Update existing live cron prompts without deleting owner schedule**

Run this script from repo root:

```bash
python3 - <<'PY'
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

pipeline = Path("hermes/pipeline-prompt.txt").read_text(encoding="utf-8")
retro = Path("hermes/retro-prompt.txt").read_text(encoding="utf-8")

raw = subprocess.check_output(
    ["docker", "compose", "exec", "-T", "backend", "sh", "-lc", "cat /hermes-state/cron/jobs.json"],
    text=True,
)
data = json.loads(raw)
for job in data.get("jobs", []):
    if job.get("name") == "tgchan-pipeline":
        job["prompt"] = pipeline
    elif job.get("name") == "tgchan-retro":
        job["prompt"] = retro

with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write("\n")
    tmp = f.name

subprocess.check_call(
    ["docker", "compose", "exec", "-T", "backend", "sh", "-lc", "cat > /hermes-state/cron/jobs.json"],
    stdin=open(tmp, encoding="utf-8"),
)
Path(tmp).unlink(missing_ok=True)
PY
```

Expected: script exits 0. Existing schedules, enabled flags, counters, and job ids remain intact; only prompts change.

- [ ] **Step 4: Verify live state**

Run:

```bash
rtk docker compose exec -T backend sh -lc '
  echo "--- SOUL skill refs"
  rg "news-post-writer|retro-post-writer|tech-article-writer|editorial-polisher" /hermes-state/SOUL.md
  echo "--- cron prompt refs"
  python - <<PY
import json
data=json.load(open("/hermes-state/cron/jobs.json"))
for j in data.get("jobs", []):
    if j.get("name") in {"tgchan-pipeline", "tgchan-retro"}:
        print(j["name"], j["prompt"][:160].replace("\\n", " "))
PY
'
```

Expected: skill names are present in live SOUL and cron prompts reference the relevant skill.

## Task 10: Refresh hermes-prompts.md Documentation

**Files:**
- Modify: `hermes-prompts.md`

- [ ] **Step 1: Rewrite documentation overview**

Update `hermes-prompts.md` so it documents:

```text
- SOUL.md is now compact identity/routing/safety.
- Editorial workflows live in Hermes skills:
  - news-post-writer
  - retro-post-writer
  - tech-article-writer
  - editorial-polisher
- pipeline-prompt.txt and retro-prompt.txt are short cron triggers that invoke skills.
- MCP tool descriptions/backend guards own operational details.
- save_draft returns style_warnings only for objective Unicode artifacts and memory_warning for empty topics.
- Live SOUL and live cron prompts are persisted in Docker volume and require explicit update after backup.
```

- [ ] **Step 2: Include current prompt contents**

Keep the same useful shape as the current file:

```markdown
# Промпты агента Hermes

## 1. SOUL.md
```markdown
...
```

## 2. Skills
### news-post-writer
```markdown
...
```
...

## 3. pipeline-prompt.txt
```text
...
```

## 4. retro-prompt.txt
```text
...
```
```

- [ ] **Step 3: Verify docs mention backups and live-state caveat**

Run:

```bash
rtk rg -n "backup|бэкап|/hermes-state|news-post-writer|style_warnings|CJK" hermes-prompts.md
```

Expected: all listed concepts appear.

## Task 11: Verification

**Files:**
- No new files unless fixing issues found by verification.

- [ ] **Step 1: Run backend tests**

Run:

```bash
cd backend && .venv/bin/python -m pytest -q
```

Expected: tests pass. If tests require services not running, start only required services with `docker compose up -d db` and rerun.

- [ ] **Step 2: Build Hermes**

Run:

```bash
rtk docker compose build hermes
```

Expected: build passes.

- [ ] **Step 3: Verify Hermes runtime config after restart**

Run:

```bash
rtk docker compose up -d hermes
rtk docker compose exec -T hermes sh -lc '
  python3 - <<PY
import yaml
data=yaml.safe_load(open("/root/.hermes/config.yaml")) or {}
disabled=data.get("agent", {}).get("disabled_toolsets", [])
assert "skills" not in disabled, disabled
for dangerous in ["terminal", "code_execution", "browser", "file", "web"]:
    assert dangerous in disabled, (dangerous, disabled)
print("config ok")
PY
  test -f /root/.hermes/skills/news-post-writer/SKILL.md
  test -f /root/.hermes/skills/retro-post-writer/SKILL.md
  test -f /root/.hermes/skills/tech-article-writer/SKILL.md
  test -f /root/.hermes/skills/editorial-polisher/SKILL.md
  echo "skills ok"
'
```

Expected:

```text
config ok
skills ok
```

- [ ] **Step 4: Verify no accidental secrets are in diff**

Run:

```bash
rtk rg -n "TELEGRAM_BOT_TOKEN|api_hash|api_id|session|POSTGRES_PASSWORD|sk-" hermes backend docs hermes-prompts.md || true
```

Expected: no newly added secrets. Mentions in docs/examples are acceptable only if they are variable names, not values.

- [ ] **Step 5: Check git status if available**

Run:

```bash
git status --short
```

Expected: if this is a git repo, shows only intended files and possibly untracked `backups/`. If not a git repo, report that git status is unavailable.

## Task 12: Final Report

**Files:**
- No file changes.

- [ ] **Step 1: Prepare final implementation report**

Report these exact items:

```text
Implemented:
- Hermes skills enabled; dangerous toolsets remain disabled.
- Project skills installed: news-post-writer, retro-post-writer, tech-article-writer, editorial-polisher.
- SOUL.md reduced to identity/safety/routing.
- Pipeline and retro prompts now invoke skills.
- save_draft returns CJK style_warnings and empty-topics memory_warning.
- hermes-prompts.md refreshed.

Backup:
- <backup_dir>

Verification:
- backend pytest: <passed/failed with exact command>
- Hermes build: <passed/failed>
- Runtime config: skills enabled, dangerous toolsets disabled: <passed/failed>

Rollback:
1. Restore repo files from <backup_dir>/repo/.
2. Restore live SOUL:
   docker compose exec -T backend sh -lc 'cat > /hermes-state/SOUL.md' < <backup_dir>/live/SOUL.md
3. Restore live cron:
   docker compose exec -T backend sh -lc 'cat > /hermes-state/cron/jobs.json' < <backup_dir>/live/jobs.json
4. Prefer restoring live config by reverting hermes/entrypoint.sh and rebuilding/restarting Hermes.
```

- [ ] **Step 2: Commit if git is available**

If `git status` works, commit code/docs changes but do not commit `backups/` unless the owner explicitly requests it:

```bash
git add hermes backend hermes-prompts.md docs/superpowers/plans/2026-07-10-hermes-skills-prompt-architecture.md
git commit -m "refactor: move Hermes editorial workflows into skills"
```

Expected: commit succeeds. If this is not a git repo, skip and report that commit was unavailable.

