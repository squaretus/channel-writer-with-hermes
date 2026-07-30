# Persona (SOUL.md)

## Назначение

У personal и editorial отдельные SOUL в собственных persistent `HERMES_HOME`. Personal остаётся
domain-neutral универсальным помощником; editorial хранит вкус/характер канала. SOUL задаёт
суждение, но не является security boundary: rails и credentials живут вне него.
Personal SOUL закрепляет роль главного оркестратора: общий specialist skill catalog доступен для
выбора, длительная specialist-работа идёт через audited non-publishing delegation, а точные
owner-requested действия — через direct guarded tools без копирования raw secrets в LLM container.

## Жизненный цикл

- Image содержит `SOUL.personal.md` и `SOUL.editorial.md` как seed.
- `state_init.py` копирует соответствующий seed только если `/var/lib/hermes/SOUL.md` отсутствует.
- После первого запуска файл на volume авторитетен и переживает restart/recreate/rebuild.
- Owner редактирует `/soul?instance=...`; editorial agent может менять только свой SOUL, personal
  orchestrator — personal/editorial через разрешённый MCP и только после согласования с владельцем.
  Изменение применяется со следующей session.
- Каждая запись создаёт `soul_versions` с `instance`, author, content и timestamp; revert создаёт
  новую версию, история не переписывается.

## Файлы и API

- `backend/app/services/soul.py`, `models/soul_version.py`, `schemas/soul.py`.
- `backend/app/api/v1/admin_soul.py`: GET/PUT, versions/detail/revert, обязательный instance.
- `backend/app/mcp/tools/read_soul.py`, `edit_soul.py` — только profiles, которым это разрешено.
- Paths: `settings.hermes_paths(instance).soul_path` на
  `tgchan_hermes_personal_state` / `tgchan_hermes_editorial_state`.

## Инварианты

- Content non-empty, максимум 20k chars, atomic temp + `os.replace`.
- File — current truth; Postgres — version history.
- Missing path/file мягко возвращает `unavailable`, schema/path error не должен ронять admin UI.
- Hard rails, MCP allowlists, bot tokens и model policy запрещено переносить в SOUL.
- Repo seed не перетирает owner/agent edits после первого запуска.

## Риски

- Backend/MCP без правильного instance-specific mount/path увидит `unavailable`.
- Running session уже содержит prompt snapshot; для live chat нужен новый session/reset.
- Prompt-injection markers — best-effort UX guard, не замена physical capability boundaries.

## Related

- `modules/hermes.md`
- `modules/editorial-rails.md`

## Переезд экрана (30.07.2026)
Экран «Персона» стал вкладкой агента: `/agents/[key]?tab=persona`
(`frontend/src/components/agents/AgentPersonaTab.tsx`). Роут `/soul` оставлен редиректом,
чтобы не ломать закладки. Бэкенд (`admin_soul.py`) не менялся. См. modules/agent-console.md.
