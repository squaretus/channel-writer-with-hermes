# Rollout / rollback двух Hermes

## До переключения

1. `docker compose config --quiet` и `docker compose -f compose.override.production.yaml config --quiet`.
2. Снять backup старого Hermes volume/state, `.env` и Postgres. Не выводить secrets в лог/отчёт.
3. Запустить миграции до `0035`; проверить `alembic_version`.
4. Создать два уникальных Telegram bots. Только editorial выдать права администратора канала.
5. Сгенерировать все MCP/API/sandbox secrets независимо; проверить, что Compose services получают
   только свои variables.
6. Оставить `EDITORIAL_CRON_ENABLED=false`, `TG_AUTOPUBLISH_ENABLED=false`.
7. Seed `SOUL.personal.md`/`SOUL.editorial.md` копируется только в пустой state-volume. Если volume уже
   существовал, сравнить активный SOUL через `/soul` с новой версией и перенести нужные изменения
   вручную: образ намеренно не перезаписывает накопленную личность и память.

## Shadow

1. Поднять stack, проверить startup summary: personal `custom/general` + personal/workspace;
   editorial `custom/editorial` + interactive/cron + `editorial-hourly`.
2. В `/model` открыть карточки провайдеров и назначить их нужным агентам. Проверить отдельно
   текстовые, embedding и speech цепочки; провайдер без назначения не должен попасть в запрос агента.
3. Вручную запустить несколько editorial research/draft runs и один cron slot в shadow. Проверить
   `/runs`: профильность темы, два домена, evidence quotes, dedup, rationale/outcome, точный
   shadow-preview текста/источников/media и отсутствие send.
4. Проверить personal: planning, generic research, memory, workspace fixture, общий specialist catalog,
   named supervisor task и точное owner-requested действие через direct guarded tool. Raw channel
   credentials не должны появляться в personal LLM container; delegated `research|draft|task` run
   не должен видеть channel publish/maintenance tools.
5. Проверить `/skills`: один и тот же repo-managed catalog виден personal/editorial, learned personal
   skill переживает recreate, repo skill hash не меняется и не shadow-ится локальным.

## Canary / full

1. Включить `EDITORIAL_CRON_ENABLED=true`, оставить autopublish false минимум на 10 наблюдаемых slots.
2. После ручной оценки включить `TG_AUTOPUBLISH_ENABLED=true` на 3 canary slots.
3. Любой hard eval failure, duplicate send, unknown permission/model drift → немедленно вернуть
   `TG_AUTOPUBLISH_ENABLED=false` и при необходимости `EDITORIAL_CRON_ENABLED=false`.
4. Full rollout — только после canary; успех не измеряется количеством постов, skip нормален.

## Rollback

1. Сначала выключить autopublish и cron — listener/backend/personal продолжают работать.
2. Вернуть предыдущий compose/image и старый state-volume из backup. Новые nullable tables/fields не
   удалять: rollback приложения должен их игнорировать.
3. Не откатывать опубликованный Telegram side effect автоматически. Сопоставить post/run audit и
   решать удаление отдельно с владельцем.
4. После восстановления проверить оба bot tokens на отсутствие двойного long polling.

## Локальная репетиция с конфигурацией сервера

1. Зафиксировать remote project path и список running services; backup локального `.env`.
2. Остановить remote Compose, безопасно перенести конфигурацию без печати secrets.
3. Локально принудительно задать `EDITORIAL_CRON_ENABLED=false`, `TG_AUTOPUBLISH_ENABLED=false` и
   не запускать Telegram gateways с production bot tokens до явного теста.
4. Выполнить manual shadow runs, сохранить темы/тексты/sources/outcomes.
5. В `finally`-порядке остановить локальный stack, восстановить локальную конфигурацию и поднять
   remote Compose; проверить health и cron state. Remote downtime считается незавершённой работой,
   пока сервисы не восстановлены.
