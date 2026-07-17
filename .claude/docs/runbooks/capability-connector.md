# Подключение capability / MCP connector

Новый домен подключается без правок SOUL и существующих редакционных skills.

1. Добавить физический server-side profile/tool modules. Read и write поверхности должны быть разными; write endpoint не публикуется в read-профиле.
2. Добавить `hermes/capabilities/*.yaml`: instance, contexts, server, endpoint/token env, точный список tools, risk, confirmation, secrets, network и ownership.
   Для любой capability не-personal instance добавить её id в `delegates` personal orchestrator
   capability и предоставить безопасный delegated entry point; CI проверяет полноту покрытия.
3. Для read использовать `risk: read` + `confirmation: never`. Любой write требует отдельного manifest и `confirmation: always|tool_guarded`.
4. Передать credential только нужному Compose service и поместить его только в нужную internal network. Не использовать общий `env_file` с секретами обоих Hermes.
5. Добавить skill, который объясняет workflow, но не является security boundary. Repo-managed
   specialist skills остаются immutable, входят в общий каталог personal и specialist; learned skills
   не создают capabilities.
6. Добавить positive eval выбора capability напрямую personal или через named delegation и negative
   eval отсутствия raw credentials/неподтверждённого write. Сверить manifest union с реальным `tools/list`.
7. Запустить schema/config/runtime tests, eval runner, `docker compose config` для dev/prod и smoke с неправильным manifest — gateway обязан не стартовать.
8. Включать write после owner approval/canary. Для autonomous side effect заранее определить idempotency key, execution slot, explicit finish и audit outcome.

Аудит после rollout: `/api/v1/admin/skills?instance=...`, startup capability revision/ids, tool trace и отсутствие credentials в логах/config summary.
