# Дизайн — Админ-чат (переписка с Hermes) + тела ошибок в /usage

Дата: 2026-07-09. Статус: одобрено владельцем (решения собраны опросом grill-me).

## Зачем

Две дебаг-фичи админки:
1. **Админ-чат** — вкладка с TG-перепиской владельца и Hermes-бота в формате чата (баблы),
   чтобы разбирать поведение агента («когда гермес делает ерунду»).
2. **Тела запросов в /usage** — клик по строке «Последних запросов» открывает деталку
   с телом запроса и ответа/ошибки провайдера.

## Ключевые решения (владелец)

| Вопрос | Решение |
|---|---|
| Источник переписки | Прямое чтение SQLite `state.db` Hermes через общий том (симлинк). БЕЗ копии в Postgres, без синка. |
| Время редактирования | Не будет — Hermes хранит только timestamp создания. |
| Объём чата | Всё: TG-диалог + cron-сессии; tool-вызовы и reasoning — тумблером «служебные». |
| Лайв-обновление | Нет. Данные читаются при открытии страницы; F5 / кнопка «Обновить». |
| Тела запросов | Только у ОШИБОК (network / non-200 / in-stream). Успешные — без тел → ретеншн не нужен. |
| Макет чата | Две панели как в TG: слева сессии, справа баблы. |

## Архитектура

### Админ-чат

- Hermes хранит историю в `~/.hermes/state.db` (SQLite WAL): `sessions`
  (source=telegram|cron, user_id, chat_id, display_name, started_at, message_count) и
  `messages` (role user/assistant/tool/session_meta, content, tool_calls, reasoning,
  timestamp, platform_message_id).
- Новый named volume `tgchan_hermes_state` монтируется в hermes и backend как `/hermes-state`
  (rw у обоих — читателю WAL нужен write на `-shm`). Entrypoint hermes при старте переносит
  существующий `state.db` на том (если том пуст) и ставит симлинк
  `~/.hermes/state.db → /hermes-state/state.db`. SQLite резолвит симлинк → `-wal`/`-shm`
  живут на томе. Бонус: история переживает пересборки контейнера.
- Backend читает файл напрямую: `services/hermes_chat.py`, stdlib `sqlite3`,
  `file:...?mode=ro` + `PRAGMA query_only=ON`, вызовы через `asyncio.to_thread`.
  Ошибка/отсутствие файла → мягкий `{unavailable: true}` (заглушка на фронте, не 500).
- API: `GET /admin/chat/sessions`, `GET /admin/chat/sessions/{sid}/messages?before_id=&limit=`.
- UI `/chat/{sid?}` (optional catch-all, URL-паттерн деталок): слева список сессий
  (бейдж TG/cron, имя/время/счётчик), справа баблы (владелец справа `bg-accent`, Hermes слева
  `bg-bg-tertiary`), разделители дней, «Показать раньше» (before_id), длинные тексты свёрнуты,
  тумблер «служебные» (tool-вставки + reasoning). Риск: схема state.db внутренняя для
  Hermes 0.18 — при апгрейде страница деградирует в заглушку.

### Тела ошибок в /usage

- `llm_usage` + колонки `request_body`, `response_body` (Text, default ''), миграция 0017.
  Пишутся ТОЛЬКО при ошибке: network (запрос), non-200 (запрос+тело ответа),
  in-stream error (запрос + 16КБ-хвост потока). Кап 200 000 симв. с маркером. Test/probe — тоже.
- Список recent тела НЕ тянет (deferred) — отдаёт `id` + `has_bodies`.
  Деталка: `GET /admin/llm-usage/{usage_id}`.
- UI: /usage переезжает в `[[...id]]`, клик по строке → `UsageDetailDialog`
  (мета + error_detail + блоки «Запрос»/«Ответ» через общий `ui/CodeBlock`).
- Общий `ui/CodeBlock` извлекается из `ToolDetailDialog.SourceBlock` (collapse + copy + pre),
  переиспользуется в трёх местах: тулы, деталка usage, tool-вставки чата.

## Тесты

- `test_hermes_chat.py` — tmp-SQLite: list_sessions/get_messages/unavailable.
- Роуты admin_chat — подмена пути state.db; 404 на чужой sid.
- llm_usage: кап тел, deferred в recent, has_bodies, деталка 200/404;
  прокси-ветки ошибок пишут тела, успешные — нет.
