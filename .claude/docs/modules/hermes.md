# Hermes: два физических агента

## Назначение

Один pinned image Hermes Agent `v2026.6.5` запускается двумя Compose services:

- `hermes-personal` — универсальный помощник владельца: planning, memory, research, persistent skills,
  supervisory MCP и изолированный workspace;
- `hermes-editorial` — отдельный редактор канала: собственный Telegram bot, SOUL, state, skills,
  API Server и часовой cron.

Это разные процессы, bot identities и полные `HERMES_HOME`; общий backend не маршрутизирует задачи по
ключевым словам. Personal сам выбирает skill/MCP, а редактор сам выбирает тему/ракурс или skip.

## Ключевые файлы

- `hermes/Dockerfile` — pinned tag/commit + checksum installer; общий image обоих инстансов.
- `hermes/entrypoint{,-personal,-editorial}.sh` — identity, state init, config, fail-fast runtime и cron.
- `hermes/SOUL.personal.md`, `SOUL.editorial.md`, `channel-profile.md` — независимый характер.
- `hermes/config/*.yaml` — built-in platform toolsets; MCP добавляются из manifests.
- `hermes/capabilities/*.yaml`, `capability_manifest.py` — строгие read/write capabilities.
- `hermes/autonomous_jobs/*.yaml`, `autonomous_job_manifest.py` — явные capabilities, slot,
  idempotency и finish каждого autonomous context; ambient inheritance отсутствует.
- `hermes/skills/` — общий repo-managed каталог specialist workflows; immutable в image и доступен
  обоим агентам для выбора/чтения. Включает официальный bundled `humanizer`, скопированный в
  repo-managed каталог, чтобы editorial видел его без подключения всего bundled-набора.
- `hermes/skill_guard.py` — startup обоих агентов запрещает локальному skill занять имя repo-managed.
- `hermes/evals/` — executable YAML cases + JSON traces; hard failure даёт exit 1.

## Состояние

- `tgchan_hermes_personal_state` → `/var/lib/hermes`: полный personal home, включая SOUL, memory,
  sessions, tasks, cron, installed/learned skills.
- `tgchan_hermes_editorial_state` → `/var/lib/hermes`: независимый editorial home.
- `tgchan_hermes_workspace` — только артефакты sandbox; не является home агента.

`state_init.py` seed-ит SOUL только при первом запуске. Текущий state на volume авторитетен и не
затирается rebuild. Старый single-agent state мигрируется только в editorial и помечается marker.

## Полномочия

Physical MCP registries:

- `personal`: generic research, read-only post/feed, supervisor (no workspace-approval tools anymore);
- `editorial-interactive`: feed/research, channel maintenance (edit/delete post), persona (no draft/approval tools — channel is autonomous);
- `editorial-cron`: feed/research, one-shot image receipt, guarded publish/finish;
- `editorial-delegated`: API research/task surface без channel publish/maintenance/persona tools;
- `agent-sandbox`: workspace list/read/search + guarded write/delete/exec.

Personal — orchestrator superset по функциям: через свой server-side registry ему напрямую доступны
те же guarded editorial tools, поэтому точное поручение владельца не требует небезопасного API-mode.
`list_editorial_capabilities` показывает общий каталог, а `request_editorial_run(mode, skill)`
делегирует только `research|task` (режим `draft` убран) в отдельный `editorial-delegated` endpoint. В этом registry
физически нет channel publish/maintenance/persona tools. Каталог возвращает `delegation_modes` для
каждого skill; cron/direct-only workflow нельзя ошибочно запустить через API. Манифест personal capability перечисляет
`delegates`; manifest compiler требует, чтобы каждая capability будущего specialist instance была
достижима из оркестратора.

У registries отдельные bearer tokens и Docker networks. LLM-контейнер personal не получает
editorial bot/API key: channel credential находится внутри `mcp-personal`, который раскрывает только
явно разрешённые guarded tools. Sandbox не имеет сети, Postgres, Docker socket или state mounts.
Client `tools.include` уменьшает контекст, но security boundary — физический server-side profile.
Опасные sandbox-записи гейтятся нативно: capability `21-workspace-guarded-write` имеет
`confirmation: always`, поэтому Hermes сам спрашивает владельца `clarify`-кнопками в Telegram перед
записью. Прежний backend-механизм (MCP-тулы `request_/decide_/get_workspace_approval`, one-shot token,
таблица `workspace_approvals`, секрет `SANDBOX_APPROVAL_SECRET`) выпилен целиком.

## Модели и autonomous job

- Personal model alias: `custom/general`.
- Editorial alias: `custom/editorial`.
- Одна запись `llm_providers` может быть доступна любому числу агентов через
  `llm_provider_agents`; ключ, модель, квота и позиция при этом остаются общими.
- `fallback_providers=[]` в Hermes: backend сам фильтрует провайдеры по physical agent и выполняет
  quota-aware failover внутри выбранной категории.
- Chat и STT предъявляют proxy тот же instance-specific MCP credential; backend сверяет его с model
  alias. Personal не может запросить editorial membership простой подменой `model` и наоборот.
- `editorial-hourly` явно перечисляет `editorial-cron-research`,
  `editorial-autonomous-publish`, `editorial-image-generation` и не наследует personal capabilities.
- `TG_PIPELINE_SCHEDULE=0 * * * *`; `EDITORIAL_CRON_ENABLED=false` полностью паузит jobs.

## Запуск и проверки

```bash
docker compose up -d --build
docker compose exec hermes-editorial hermes cron run tgchan-pipeline
backend/.venv/bin/python hermes/evals/runner.py \
  --cases hermes/evals/cases --traces hermes/evals/fixtures/passing \
  --report /tmp/hermes-eval-report.json
```

Startup не запускает gateway, если не совпадают Hermes version, manifest metadata, required MCP или
platform toolsets. Summary содержит только ids/revisions/routes, без URL credentials.

## Инварианты

- Только editorial bot может быть администратором публичного канала.
- Autonomous publish существует только на `editorial-cron` и требует dedup `clear` (единственный
  контент-блок); `run_id` — запись прохода, закрытый проход публикацию НЕ блокирует (0037 сняла
  UNIQUE, один пост в час держит cron). Evidence и требование двух доменов убраны; источников 1..N.
  Draft/approval-путь удалён целиком — канал публикует сразу.
- Общие repo-managed specialist skills нельзя подменить persistent skill с тем же name ни в одном instance.
- Публичный текст из `news-autopublisher` и `retro-post-writer` проходит финальный `humanizer`
  (`editorial-polisher` тоже оставлен); скилл `news-post-writer` удалён вместе с draft-путём.
- Learned personal skills переживают recreate и не создают новую capability.
- Сгенерированная картинка — максимум один provider call на slot; publish принимает её только по
  ready receipt того же run с canonical path + SHA-256.
- После изменения MCP schemas пересоздать соответствующий Hermes, потому что gateway кэширует
  `tools/list`.

## Админка

- `/chat`, `/soul` выбирают personal/editorial.
- `/cron` — расписание editorial.
- `/runs` — candidates, rationale, dedup, image receipt, outcome/post и точный shadow-preview.
- `/skills` — ownership/version/hash persistent skills.
- `/model` — общие цепочки провайдеров; доступ агентам задаётся searchable multiselect внутри
  карточки каждого провайдера.

## Связанные документы

- `modules/editorial-rails.md`
- `modules/mcp.md`
- `runbooks/hermes-dual-agent-rollout.md`
- `runbooks/capability-connector.md`
