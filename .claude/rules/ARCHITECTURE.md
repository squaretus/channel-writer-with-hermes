# Архитектура — telegram-channel

## Стек

- **backend**: Python 3.12, FastAPI, SQLAlchemy 2 async + asyncpg, PostgreSQL, Alembic, Poetry,
  Telethon (user-session, только чтение), python-socks. Процесс `listener_main.py` — event-listener'ы.
- **frontend**: Next.js 15 + React 19 + Tailwind v4 (shadcn-стиль). Лайв — SSE, фильтр — `period`.
- **Оркестрация (Срез 2) — Hermes Agent** в Docker: генерация через локальную Ollama (хост,
  `host.docker.internal:11434/v1`, модель `hermes-q25` = qwen2.5:7b-instruct @ 64k), наши ручки —
  MCP-сервер (`mcp_main.py`, FastMCP HTTP), родной cron Hermes. **n8n не используется.**
- **Фоновые задачи — Procrastinate** (Postgres-очередь, аналог Celery): отдельный сервис `worker`
  (тот же backend-образ, `python -m procrastinate --app=app.tasks.task_app worker`). Индексатор новостей
  в Qdrant (`app/tasks/indexing.py`, periodic). Схему очереди воркер накатывает сам (в Alembic её нет).
  Listener остаётся отдельным процессом (не Procrastinate-джоба).
- **Векторное хранилище — Qdrant** (сервис `qdrant`, адрес `qdrant:6333` хардкодом в `vector_store.py` —
  все контейнеры в одной сети, env-переменной нет): RAG-поиск новостей, коллекция на (provider, model,
  dims). Нет embedding-провайдера / Qdrant недоступен → поиск на ilike-фолбэке.
- Деплой — **Docker Compose** (db + backend + listener + mcp + hermes + worker + qdrant + frontend + caddy + searxng + cloak;
  `compose.yaml`, ВСЕ переменные — в `.env` через `env_file` (inline `environment:` не используем, кроме
  self-конфига стороннего образа searxng); порты на 127.0.0.1). Single-instance: контейнер на сервис +
  Postgres advisory-lock в listener.
- **Ресёрч-сервисы**: `searxng` (self-hosted метапоиск для MCP-тула `web_search`) и `cloak`
  (`cloakhq/cloakbrowser`, `cloakserve` = CDP на :9222) — стелс-Chromium, основной фетчер `read_url`.

## Команды запуска

```bash
# backend (из backend/)
.venv/bin/alembic upgrade head                   # миграции
.venv/bin/uvicorn app.main:app --reload          # API :8000
.venv/bin/python listener_main.py                # listener
# frontend (из frontend/)
npm run dev                                       # админка :3000
# весь стек / только Postgres с проброшенным портом для natively-запуска
docker compose up -d --build
docker compose -f compose.yaml -f compose.local-ui.yaml up -d db
```

**Тестов в проекте нет** — решение владельца (16.07.2026): `backend/tests/` удалён, pytest из
зависимостей убран. Проверка изменений — ревью + живой прогон на сервере.

## Дерево верхнего уровня

```
telegram-channel/
├── README.md                 # + агентная инструкция запуска на сервере (Docker)
├── compose.yaml              # весь стек: db + backend + listener + mcp + hermes + frontend + caddy
├── .env / .env.example       # переменные и порты (порты на 127.0.0.1)
├── parse_tg/                 # бандлы аккаунтов (creds/session/tdata) — В GITIGNORE
├── backend/
│   ├── app/                  # main, config, database, models, schemas, services, api/v1, telegram/, tasks/
│   ├── alembic/              # async-миграции (head 0026 = editorial_runs; 0025 = post_research_sources + listener heartbeat; 0024 = accounts.reconnect_requested_at; 0023 = indexed_by + posts.title)
│   ├── listener_main.py      # процесс listener'ов (advisory-lock = single-instance)
│   ├── mcp_main.py           # тонкий вход MCP-сервера (реестр+тулы в app/mcp/)
│   ├── check_session.py      # проверка сессии аккаунта
│   └── Dockerfile            # общий образ backend/listener/mcp
├── hermes/                   # Dockerfile (install.sh) + entrypoint.sh + SOUL.md (Срез 2)
├── frontend/                 # src/{app/{feed,accounts},lib} + Dockerfile
├── caddy/                    # Caddy reverse-proxy (Dockerfile + Caddyfile): / → фронт, /api → бэк (SSE)
└── docs/superpowers/         # планы/спеки дизайна (в .gitignore)
```

## Модули

- **backend-api** — FastAPI: аккаунты (`api/v1/admin_accounts.py`, вкл. онбординг из бандла
  `POST /accounts/upload` → `services/onboarding.py`, только структурная валидация без сети),
  сообщения + SSE (`admin_messages.py`; `PATCH /admin/messages/{id}` — inline-смена статуса; ручные
  переходы — матрица `MANUAL_TRANSITIONS` в `services/messages.py` (`apply_manual_status`), ручной
  `posted` запрещён → 422; DELETE новости-источника поста → 409 (guard в `delete_message`); серверные
  мульти-фильтры `?status=&channel=` + `GET /admin/messages/channels` — опции фильтра из всей таблицы),
  посты (`admin_posts.py`: `DELETE` = ПОЛНОЕ удаление — из канала ботом + из БД, источники → pending;
  `PATCH {text}` — правка текста, у posted и в канале; правила текста — `post_actions.validate_post_text`:
  пустой / >4096 / подпись >1024 у «фото+подпись» → 422, статус не draft|posted → 409; общая логика
  admin/MCP — `services/post_actions.py`),
  фиды (`GET /admin/feeds?q=` — ilike-поиск; url/title валидируются в pydantic-схемах: strip + `^https?://`),
  сервисы в `app/services/*`. Граница Telethon — `app/telegram/`.
  Статусы новости: `pending | posted | rejected | archived` (`analyzed` выпилен миграцией 0011);
  `posted` ставит только система (publish/approve_draft через системный `set_message_status`).
- **listener** — `listener_main.py` + `app/telegram/listener.py`: персистентные Telethon-listener'ы
  (event-driven, read-only, прокси опционален), пишут входящие в Postgres (`status=pending`).
  Reconcile-цикл (`services/reconcile.py`) динамически подхватывает добавленные / снимает удалённые аккаунты.
  **Ретрай упавшей сессии — плоский, раз в `reconnect_retry_interval` (30 мин)**: и health-drop живого
  listener'а, и ошибка старта ставят в `failed` фиксированный cooldown (`retry_cooldown_cycles`), а не
  экспоненту (реже долбёжка → меньше риск бана). **Ручной форс из админки** — кнопка «Переподключить»
  (`POST /admin/accounts/{id}/reconnect` → `accounts_svc.request_reconnect` ставит `status=reconnecting` +
  флаг `accounts.reconnect_requested_at`, миграция 0024); listener читает флаг (`select_reconnect_requests`),
  сбрасывает cooldown, снимает живой listener и гасит флаг (`clear_reconnect_request`) → переподнятие в том
  же цикле. Флаг — единственный канал API-процесс → listener (общая только Postgres).
- **rss-sources** — RSS/веб-источники (Hacker News и т.п.), управляются из админки (экран «Источники»).
  Таблица `feeds`, CRUD `api/v1/admin_feeds.py`. Фоновый поллер `app/rss_poller.py` (в lifespan backend):
  fetch (httpx) → parse (feedparser) → чистая нормализация `app/services/rss.py` → та же таблица `messages`
  (`source_type='rss'`, `account_id=NULL`, картинка скачивается в media_dir). Единая лента с TG для агента через MCP.
- **archiver** — `app/archiver.py` (`run_archiver` в lifespan рядом с RSS-поллером): раз в час уводит `pending`
  старше `pending_max_age_days` (14) в статус `archived` (не удаляет). Свежая лента (`get_pending`) чистая,
  старьё — в архив для ретро-постов (`get_archive` → ретро-пайплайн). Свежесть: агент видит `now`/`age_days`
  (get_pending) и `date` статьи (read_url/web_search) → основной поток постит только актуальное.
- **approval** — одобрение постов перепиской (пайплайн НЕ автопостит). MCP-тулы `save_draft`/`get_latest_draft`/
  `edit_draft`/`approve_draft`/`reject_draft`/`delete_draft` (черновик = `posts.status='draft'`; delete_draft
  стирает черновик из БД, новость остаётся в обороте — в отличие от reject). **Черновик = ЧИСТЫЙ текст
  канала** (`strip_for_channel` в save/edit: без CTA и строки «Источник»). **Превью владельцу шлёт
  ПЛАТФОРМА, не модель**: save_draft/edit_draft сами отправляют в личку (`TELEGRAM_HOME_CHANNEL`,
  `helpers._notify_owner_draft`, `summary`) РОВНО ДВА сообщения — шапка «Предложение нового поста»
  (draft_id + Тема=summary + статус картинки) / сам пост (HTML-рендер, как в канале) с источниками
  в конце ТОГО ЖЕ сообщения; каждое сообщение с HTML→plain-фолбэком. Модель ПОСЛЕ save_draft молчит
  (тема уже в шапке) — раньше было 3 сообщения платформы + отчёт модели = 4 (шум/расход, регресс 10.07).
  Модель не перепечатывает пост (перепечатка раздувала контекст до 22k токенов и ломала символы).
  Все draft-тулы принимают
  опциональный `draft_id` (без него — последний); одобрение = `approve_draft(draft_id)` публикует
  СОХРАНЁННЫЙ текст. SOUL ведёт диалог. Гарды: `_existing_message_ids` фильтрует битые source_id
  ДО отправки (иначе FK откатывал запись после send — пост-сирота в канале), publish при упавшей
  БД-записи возвращает ok+warning (пост уже в канале — факт не теряем).
- **editorial-rails** — границы автономного редактора. **Принцип: backend держит рельсы, тему и стиль
  выбирает агент.** Рельсы: (1) **event-дедуп** (`services/event_dedup.py`) — блокирует ТОЛЬКО тот же
  инфоповод тремя слоями `same_source` (новость уже стала постом, через `post_sources`) → `same_url`
  (тот же canonical URL, `research_sources.canonical_url` схлопывает utm/amp/www/якорь) → `same_event`
  (эмбеддинг title+summary против постов за `event_dedup_window_hours`, порог `event_dedup_similarity`
  =0.86). Нет embedding-провайдера / Qdrant → вердикт `unavailable` и **fail-open** (молчаливое «дублей
  нет» опаснее пропущенного дубля; для этого у `vector_store.search` есть `strict`). **Теги НЕ решают
  ничего** — `check_event` их даже не принимает; удалённый `overlapping_recent_post` считал дублем один
  общий тег (`ai`/`google`) и выдавливал агента на off-topic (регресс 16.07.2026: 18 отказов против 9
  публикаций → пост про Stranger Things). Дедуп на ВСЕХ путях в канал: автономный `publish_researched_post`
  — hard block, ручные `save_draft`/`publish`/`approve_draft` — warning (владелец в цикле).
  (2) **Один пост за проход** — `editorial_runs` (миграция 0026, `services/editorial_runs.py`):
  `editorial_feed` открывает run, `publish_researched_post` требует `run_id`, успех закрывает → второй
  вызов `run_closed`. **Отказ run НЕ закрывает** — агент берёт следующего кандидата (иначе канал молчал
  бы после первой отбраковки); ограничивает `MAX_PUBLISH_ATTEMPTS`=5. Висяк старше 2ч закрывается при
  открытии следующего. Таблица же даёт наблюдаемость: кандидаты, `feed_shape`, выбор, `rationale`,
  причины отказов, итог. (3) `post_style_lint.validate_autopost` блокирует только объективно сломанное
  (не по-русски, CJK, `broken_output` <300 знаков, лимит Telegram) и источники (Telegram-URL, <2 доменов);
  длина 900/3200, число абзацев и «каркас» — **warnings**, решает агент.
  **`editorial_feed`** (`services/editorial_feed.py` + одноимённый тул, только cron-поверхность) — не
  фильтр, а affordance: round-robin по `channel_key` (источник не занимает окно целиком) + `feed_shape`
  (перекос виден агенту) + `recent_posts`. Источники НЕ отключаем — перекос HN лечится представительством
  в выдаче, а не удалением фида. Тематического отбора нет нигде: тему решает агент, характер канала — в SOUL.
- **research** — ресёрч под богатый пост СВОИМИ MCP-тулами: **`web_search`** (наш тул поверх self-hosted
  **SearXNG**, compose-сервис `searxng`, `SEARXNG_URL`) находит ссылки → **`read_url`** читает статью →
  пишет по реальным фактам. **`read_url` фетчит через CloakBrowser** (compose-сервис `cloak`, `CLOAK_CDP_URL`,
  Playwright `connect_over_cdp`): рендерит JS и обходит бот-защиты (Cloudflare/пейволы), которые режут простой
  httpx; `trafilatura` остаётся ЭКСТРАКТОРОМ поверх отрендеренного HTML; httpx — бесплатный фолбэк, если `cloak`
  недоступен (`_fetch_cloak`→`_fetch_httpx`→`_extract_article`). **Нативный web-тулсет Hermes ОТКЛЮЧЁН** (`disabled_toolsets`
  содержит `web`): его гейтинг выкидывал рабочий `web_search`, но оставлял сломанный `web_extract` (SearXNG
  search-only) → путаница; поэтому и поиск, и чтение — свои тулы. Реклама отсеивается `normalize.is_ad` в
  `get_pending`. Качество упирается в силу модели (free фабрикуют).
- **mcp** — единый реестр FastMCP + тулы: `mcp_main.py` — тонкий вход (`mcp.run`), реестр в
  `app/mcp/registry.py`, общие хелперы в `app/mcp/helpers.py`, **по файлу на тул** в `app/mcp/tools/<имя>.py`
  (авто-дискавери в `tools/__init__.py`; категория тула — `@mcp.tool(meta={"category": ...})`). Витрина тулов:
  `api/v1/admin_mcp.py` `GET /admin/mcp-tools` читает ЖИВОЙ реестр (`mcp._tool_manager.list_tools()`) + `last_used_at`
  из таблицы `mcp_tool_usage` (миграция 0010) + `source` (исходник файла тула по конвенции имя==файл)
  → страница `frontend .../tools`. Тулы регистрируются нашим
  `@tool(category=...)` (обёртка над `mcp.tool`, `functools.wraps` → схема не меняется), который на каждый вызов
  пишет `last_used_at`. Ручки для Hermes поверх Postgres (streamable-http :9000), 23 тула —
  `get_pending` (свежее + `now`/`age_days`; ОБЪЕКТ `{news, showing, total_pending, has_more}` — сигнал масштаба ленты: слабая модель звала дефолтный limit=5 при 442 pending и решала «новостей нет»; глубину выбирает агент: `limit` 1..30 + `offset` — листать глубже) / **`read_message`** (ПОЛНЫЙ текст новости по id: в списках text — превью 300 симв., `text_truncated`; t.me-ссылку read_url не открывает) / **`get_posted`** (использованные новости + `post_url` + `summary`/`topics` поста) / **`recent_posts`** (что уже постил за N часов — компактно `{post_id, summary, topics, post_url, posted_at, age_hours}`, БЕЗ полных текстов; агент сверяется ПЕРЕД черновиком, чтобы не репостить) / **`find_posts`** (поиск прошлых постов по `summary`/`text`/`topics` ilike — связывание событий в нарратив) / **`get_archive`** (старьё для ретро) / `set_status` (ГРУППОВОЙ: `message_ids=[...]` одним вызовом, `{ok, updated, errors[]}` per-id) / **`delete_messages`** (групповое безвозвратное удаление; guard «источник поста» — per-id ошибка) / **`web_search`** (SearXNG, `time_range`) / **`read_url`** (парсер + `date` статьи; текст ≤6000 симв., `text_truncated`) / **`publish`** / **`delete_post`** / **`edit_post`** / **`get_post_info`** / **`latest_owner_image`** / **`read_soul`**+**`edit_soul`** (персона — см. модуль persona) + черновики (см. approval).
  **Память постов (дедуп + нарратив)**: у `posts` — `summary` (1-2 фразы) + `topics` (теги lower-case; миграция 0018).
  Заполняет агент в `save_draft`/`publish` (опц. `summary`/`topics`; фолбэк-саммари из текста, `create_post`); мягкий
  дедуп-нудж — `posts_svc.overlapping_recent_post` (пересечение тегов с постами за 24ч → `warning` в ответе, НЕ блок).
  Причина: дедуп только на `messages.hash` пропускал одно событие из двух источников → агент репостил (баг 09.07 «GPT-5.6»).
  **Источники поста — has_many**: join-таблица `post_sources` (миграция 0012, `posts.message_id` дропнут;
  порядок = порядок привязки, первый источник главный — его картинка); `save_draft`/`publish` принимают
  `source_message_ids=[...]` (легаси-`source_message_id` мерджится первым, `helpers._parse_source_ids`).
  `publish(text, source_message_id?, media_path?, source_message_ids?)` РЕАЛЬНО постит в канал ботом единым путём `bot.send_post`
  (рендер разметки модели → Telegram HTML через `normalize.md_to_html`; длинный пост с картинкой = ОДНО сообщение
  «картинка сверху + текст» через link-preview: `bot.upload_image_public` заливает картинку на uguu.se →
  `link_preview_options`, Telegram кэширует превью; фолбэк — фото+текст двумя сообщениями; telegra.ph заблокирован DPI); перед отправкой `normalize.strip_for_channel`
  срезает служебный CTA-хвост одобрения и строку «Источник» (в публичный канал не идут). Пишет пост в `posts`,
  метит новость `posted`. Картинку не терять: `save_draft`/`publish` авто-подставляют `media_path` из новости по
  `source_message_id` (`_resolve_media_path`), если агент забыл аргумент. `delete_post(post)` удаляет пост из канала
  ботом (`deleteMessage` по ссылке/`message_id`, `normalize.parse_channel_message_id`), метит пост `deleted` и
  возвращает новость в оборот. `edit_post(post, text?, media_path?)` правит опубликованный
  пост layout-aware: текст/подпись — `editMessageText`/`editMessageCaption`, картинку — `editMessageMedia` (только
  если у поста фото уже есть). `get_post_info(post)` отдаёт структуру поста (`layout`: photo+caption | photo+text |
  text-only, `can_edit_image`), чтобы агент понимал, что можно править. Для этого `publish`/`approve_draft` хранят
  id ОБОИХ сообщений: `posts.external_id` (текст/подпись) + `posts.photo_external_id` (сообщение-картинка; миграция
  0009); `bot.send_post` возвращает `SentPost(main_id, photo_id)`. Постинг делает НАШ тул, НЕ нативный `send_message` Hermes (он спрятан
  за toolset-гейтингом и локальной моделью не виден). mcp монтирует `tgchan_media:ro` (файлы картинок), `tgchan_hermes_state`
  (rw — тулы `read_soul`/`edit_soul` пишут SOUL.md на общем томе) и
  пинит `api.telegram.org` (Bot API заблокирован по DNS в РФ). Токен — `TELEGRAM_BOT_TOKEN`, канал — `TG_TARGET_CHANNEL`.
- **persona** — самоправка персоны агента (SOUL.md). Активный SOUL — ФАЙЛ на общем томе `tgchan_hermes_state`
  (`HERMES_SOUL_PATH=/hermes-state/SOUL.md`, hermes грузит его в Layer 1 системного промпта через симлинк из
  `~/.hermes/SOUL.md`; entrypoint рендерит из шаблона `first-run-only`, как cron `.seeded` → правки переживают рестарт).
  `services/soul.py` (по образцу `hermes_chat`): `read_soul`/`write_soul` (валидация: непусто/≤20000/инъекц-гард;
  **атомарная запись temp+rename**)/`list_versions`/`get_version`/`revert`; каждая запись → снимок в `soul_versions`
  (миграция 0019, автор `owner|agent`) для истории и ОТКАТА. Владелец правит из веба (`api/v1/admin_soul.py`:
  `GET/PUT /admin/soul`, `GET /admin/soul/versions[/{id}]`, `POST /admin/soul/versions/{id}/revert`; пусто/нет файла →
  unavailable), агент — MCP-тулами `read_soul`/`edit_soul` (категория «Персона»; edit_soul пишет `author=agent`).
  **Заморозка на сессию**: правка применяется со СЛЕДУЮЩЕЙ сессии (крон-прогон — свежая сессия → подхватит сразу;
  живой чат — после `session_reset`/рестарта). SOUL-подсказка велит агенту показать владельцу вариант и дождаться «да»
  перед `edit_soul`. `config.yaml` агенту НЕ доступен (риск сломать роутинг/тулы; управляется entrypoint + «Провайдеры»).
- **hermes** — `hermes/` (свой Docker-образ на install.sh): Hermes Agent, модель → Ollama на хосте,
  MCP → сервис `mcp`. Нативный Telegram (`TELEGRAM_BOT_TOKEN`/`ALLOWED_USERS`; DNS-блок РФ — `TELEGRAM_FALLBACK_IPS`).
  **home channel = ЛИЧКА владельца** (`TELEGRAM_HOME_CHANNEL`): туда идут cron-ОТЧЁТЫ, НЕ в публичный канал.
  **Голосовые понимает через STT** (`STT_ENABLED=true`): entrypoint ставит `stt.enabled=true`,
  `stt.provider=openai`, `STT_OPENAI_BASE_URL=<backend>/llmproxy/v1` (заглушка-модель `STT_OPENAI_MODEL`) →
  gateway транскрибирует входящее голосовое нашим STT-прокси (speech-провайдер из админки) и подставляет
  текст в диалог; нет speech-провайдера → прокси 503 (фолбэка нет).
  SOUL = роль редактора канала + целевой канал (`__TARGET_CHANNEL__` подставляется в entrypoint). Cron-джобы
  **`tgchan-pipeline`** (основной, свежее, `pipeline-prompt.txt`, every 3h) и **`tgchan-retro`** (ретро из архива,
  `retro-prompt.txt`, every 24h — постит ТОЛЬКО при свежем апдейте старой темы: get_archive → web_search «что
  сейчас» → гейт → черновик). Запуск: `hermes gateway run`. Ручной прогон: `hermes cron run tgchan-pipeline`.
  **cron-конфиг (`jobs.json`) на общем томе** (`~/.hermes/cron` → симлинк `/hermes-state/cron`, как state.db):
  экран «Расписание» читает его read-only; правки агента переживают рестарт. Сидинг pipeline/retro — ТОЛЬКО при
  первой инициализации тома (маркер `.seeded`), иначе grep-сидинг откатывал бы удаление задачи агентом.
  **Самоуправление расписанием: нативный `cronjob`-тулсет ВКЛЮЧЁН** (убран из `disabled_toolsets`) — владелец
  из чата просит «поставь/измени/удали задачу», агент правит своё расписание сам (list/create/update/pause/
  resume/delete; верная схема/next_run_at/защита от инъекций — из коробки; Tool Search держит схему вне промпта).
  Во время cron-ПРОГОНОВ Hermes сам жёстко гасит cronjob → самопланирование только в живом чате (SOUL-подсказка).
  **ПОСЛЕ ПЕРЕСБОРКИ mcp — `docker compose restart hermes`**: gateway переподключается к mcp,
  но может оставить УСТАРЕВШИЕ определения тулов (кэш tools/list); при смене формы результата
  тула это даёт «Tool X has an output schema but did not return structured content» на каждом
  вызове до рестарта (поймано 09.07.2026 на get_pending).
  **Контекст-бюджет** (июль 2026): включён нативный **Tool Search** Hermes — `TOOL_SEARCH_MODE=auto`
  в `.env` → entrypoint пишет `tools.tool_search.enabled` в config.yaml; модель видит ТРИ моста
  (`tool_search`/`tool_describe`/`tool_call`) вместо полных схем всех MCP-тулов и дочитывает их по
  требованию. Режим `on` пробовали и откатили (коммит e264488): модель звала прямой `get_pending`,
  которого на её поверхности нет, и жгла ходы на `tool_search`/`tool_describe`. Служебные MCP-тулы
  отключены: `mcp_servers.tgchan.tools: {prompts: false, resources: false}` (FastMCP декларирует
  capabilities даже пустыми → Hermes добавлял 4 лишних схемы). Докстринги тулов — КОРОТКИЕ (это
  промпт на каждый запрос; ужаты ~вдвое, инварианты поведения сохранены). Компрессию контекста
  Hermes НЕ настраиваем: у неё хардкод-floor 64k токенов (`MINIMUM_CONTEXT_LENGTH`), ниже потолков
  free-провайдеров не опустить; `model.context_length` < 64k Hermes отвергает. `session_reset`
  дефолтный (`both`: ежедневно в 4:00 + idle 24ч) — история чата не копится бесконечно.
- **llm-proxy** — мультипровайдерный роутинг Hermes через СВОЙ OpenAI-совместимый прокси (управление из админки).
  Hermes всегда → `backend /llmproxy/v1/chat/completions` (`app/llm_proxy.py` + `api/llm_proxy_router.py`). Прокси
  берёт провайдеров из `llm_providers` (доступные по quota сначала), снимает reasoning-параметры Hermes и ставит
  правильную форму ПО ДОКЕ каждого (`services/llm_adapt.py`: Gemini top-level `reasoning_effort`; OpenRouter объект
  `reasoning`; Groq — только reasoning-моделям; не-reasoning → ничего), кап токенов, failover до первого 200,
  SSE-стриминг (`aiter_bytes`). Статус/остаток/кулдаун — пассивно из ответов (`services/quota.parse_probe`;
  тайминг сброса лимита читается по данным каждого типа: Groq reset-*/retry-after, OpenAI retry-after-ms,
  OpenRouter x-ratelimit-reset epoch, Gemini RetryInfo retryDelay в теле).
  **Авто-ретрай упавших провайдеров** — фоновый воркер `tasks/provider_retry.py` (в lifespan через
  `Supervisor`, рядом с archiver/rss-poller): `llm_providers.due_for_retry` отбирает chat-провайдеров в
  статусе error/limited, которым пора повторная проба (по `cooldown_until` из данных провайдера; без
  тайминга — раз в `settings.provider_retry_interval`, 10 мин), и перепроверяет их лёгкой пробой
  (`quota_monitor.check_provider`). Восстановился → status=ok, кулдаун снят → следующий запрос снова берёт
  его как primary по `position` (порядок воркер НЕ меняет). Настройки — глобально в `config.py`
  (`provider_retry_enabled|interval|tick`).
  **Провайдер = ВЫБОР ТИПА из реестра** (`services/provider_types.py`, single source of truth; миграция 0015:
  `provider_type` + `extra_params` JSONB): gemini | openrouter | groq | opencode | **ollama** (локальный,
  БЕЗ ключа, `host.docker.internal` — у backend в compose `extra_hosts: host-gateway`) | **ollama_cloud**
  (`https://ollama.com/v1`, ключ обязателен, `reasoning_effort` top-level) | **kilocode** (гейтвей
  `https://api.kilo.ai/api/gateway`, OpenRouter-стиль `/models` с pricing/`:free`) | **openai_compat**
  (LiteLLM и т.п., редактируемый base_url + JSON `extra_params` — доп-параметры каждого запроса; служебные
  ключи `PROTECTED_BODY_KEYS` запрещены валидацией схем И фильтром при мердже). У fixed-типов base_url
  фиксирован реестром (клиентское значение игнорируется/422 на PATCH); `provider_type` immutable.
  **Кап токенов — ключом `token_param` типа**: opencode/groq → `max_completion_tokens` (OpenCode
  reasoning-модели ПАДАЮТ на `max_tokens`, anomalyco/opencode#5421; у Groq deprecated), остальные →
  `max_tokens`; probe тоже (`{token_param: 1}`). Листинг чат-моделей — `services/llm_models.py::list_models`
  (per-type: gemini — нативный v1beta, openrouter — фильтры tools/expiration, ollama — без Authorization,
  kilocode — free по pricing/`:free`);
  роуты: `GET /admin/llm-provider-types` (реестр для UI) и `POST /admin/llm-provider-types/{type}/models`
  (модели ДО сохранения провайдера — автозагрузка в форме добавления; POST — ключ не в URL).
  Таблица `llm_providers` (UUIDv7; +`reasoning_effort`, +quota-поля status/cooldown/remaining), CRUD
  `api/v1/admin_llm.py`. 3 пресета (Gemini/OpenRouter/Groq) сидятся при старте; ключи+reasoning вводятся в UI. **Порядком и
  ролями цепочки владеет СЕРВЕР**: `ordered_candidates`/`provider_roles` (services/llm_providers) — единая
  quota-aware логика для прокси и админ-выдачи (`LlmProviderOut.role/role_index`: primary/fallback/no_key/
  disabled); `position` из Create/Update выпилен — create ставит в конец (max+1), реордеринг только
  атомарным `POST /{id}/move` (свап + пересеквенс 0..n-1); `PATCH {model}` сам триггерит check лимита.
  **Единая проверка провайдера** (одна кнопка «Проверить» = тест модели + лимиты, отдельный `/check`-роут
  УДАЛЁН): `POST /admin/llm-providers/{id}/test` (`quota_monitor.test_provider`) — живой запрос НАПРЯМУЮ
  (не через прокси-цепочку) + попутно пишет quota-статус. По категории: **chat** → `run_provider_test`
  (вопрос модели → ответ+latency); **embedding** → `run_embedding_test` (POST `/embeddings` со строкой →
  вектор: `embedding_dims`+`embedding_preview`); **speech** → `run_speech_test` (распознаёт встроенный
  аудио-сэмпл `app/services/assets/stt_sample.m4a` → текст в `content`). Внутренний
  `check_provider` (лёгкая проба) остаётся для авто-проверки лимита при смене модели (PATCH, chat-only).
  **Hermes-конфиг статичен**
  (entrypoint: `custom/router`, fallback пуст) — `sync-model.sh` убран. Кнопки clarify в cron невозможны (Hermes
  хардкодит их off) → плановое одобрение текстом. **Учёт использования**: каждый запрос к провайдеру
  пишется в `llm_usage` (миграция 0013; FK **CASCADE** с 0016 — удаление провайдера уносит его
  историю, иначе сироты-снапшоты выглядели дублем при пересоздании; source=proxy|test|probe,
  токены/латентность/статус; ошибочные failover-попытки тоже). Прокси инжектит
  `stream_options.include_usage` в stream-запросы и парсит usage из хвоста SSE
  (`services/llm_usage.py`: extract/record fire-and-forget + агрегаты); запись учёта стрима —
  ФОНОВОЙ таской (`_record_usage_bg`, не await в finally генератора: уборка StreamingResponse
  отменяет request-таску, CancelledError пролетает мимо except Exception → строки терялись);
  `GET /admin/llm-usage?period=&source=`
  (`api/v1/admin_usage.py`) — свод/таймлайн (бакеты hour≤48ч | day)/последние запросы.
  **Ошибки логируются** (миграция 0014 `error_detail`): тела не-200, сетевые и IN-STREAM ошибки
  (Groq может отдать 200 и ошибку кадром в стриме — ловит `extract_stream_error` по хвосту);
  тексты видны в таблице «Последние запросы» на /usage. **Полные тела запроса/ответа**
  (миграция 0017 `request_body`/`response_body`, Text, кап 200k — `llm_usage.cap_body`): пишутся
  ТОЛЬКО при ошибке (network → тело запроса; non-200 → запрос+ответ; in-stream → запрос+16КБ-хвост;
  test/probe при ошибке — через служебный `_bodies`); успешные без тел (иначе БД пухнет). `recent_usage`
  тела НЕ грузит (deferred-select) — отдаёт только `id`+`has_bodies`; деталка — `GET /admin/llm-usage/{id}`
  (`usage_detail`, 404). Прокси логирует состав tools каждого
  запроса (`[proxy] msgs=… tools=…`). ВАЖНО: в чат-режиме Hermes отдаёт тулы с префиксом
  `mcp__tgchan__<имя>` — SOUL велит модели звать точное имя из списка (Groq валидирует).
  **Категория провайдера (миграция 0020, `category` chat|embedding|speech, immutable; `String(20)` без
  CHECK → добавление `speech` НЕ требует новой миграции)**: три НЕЗАВИСИМЫЕ вкладки; один реальный
  провайдер может быть несколькими строками (по одной на категорию, каждая заводится напрямую). **У КАЖДОЙ
  категории СВОЯ независимая цепочка основной→фолбэки**: `provider_roles` считает роли per-category (цикл по
  категориям → `ordered_candidates(..., category=cat)`), `ProviderRow` показывает роль-пилюлю + стрелки
  reorder на ВСЕХ вкладках (move/позиции — внутри категории). Потребляются chat, embedding И **speech**:
  chat — `build_agent_config` (agent-config hermes) + чат-прокси (`ordered_candidates` category="chat");
  embedding — RAG-индексатор/поиск; **speech — STT-прокси `POST /llmproxy/v1/audio/transcriptions`**
  (`llm_proxy.proxy_transcription` → `ordered_candidates(category="speech")`, failover, usage; multipart-
  форвард на `/audio/transcriptions`, модель/ключ провайдера, `services/transcription.py`). Голосовые в
  TG-боте Hermes: gateway транскрибирует их этим прокси (`stt.provider=openai` → backend). Авто-ретрай-
  воркер и `check_provider` при смене модели остаются **chat-only** (для speech нет лёгкой пробы без аудио
  → проверка только кнопкой «Проверить» встроенным аудио-сэмплом `run_speech_test`). **Способность типа к категории — в реестре**
  (`ProviderType.categories`, отдаётся в `ProviderTypeOut.categories`): chat — все; embedding —
  gemini/openrouter/ollama/openai_compat; speech — groq/openai_compat. Форма добавления фильтрует типы по
  вкладке. Механизм clone/«Импортировать из категории» УДАЛЁН (вкладки независимы). Листинг моделей —
  `list_models(category=)`: gemini — структурный признак (`embedContent` для embedding, speech → `[]`);
  у остальных подстрочные allowlist `_is_embedding` / `_is_speech` (whisper/transcribe; ведём вручную).
  **Кэш моделей в БД** (`llm_providers.models_cache`/`models_fetched_at`/`models_error`): `GET .../models`
  отдаёт кэш без сети, `POST .../models/refresh` (и `services/model_cache.py::schedule_models_refresh` на
  create/смену model|api_key|base_url) освежает живым запросом в фоне. `models_by_type` (форма
  добавления, до сохранения) — по-прежнему live, +param category. Титулы типов: `Ollama Local`,
  `OpenAI-совместимый` (без приписок).
- **admin-chat** — переписка владельца с Hermes-ботом + cron-прогоны для дебага («когда бот делает
  ерунду»). Читается НАПРЯМУЮ из SQLite `state.db` Hermes (общий том `tgchan_hermes_state`, симлинк
  из `~/.hermes/state.db` ставит `hermes/entrypoint.sh` до первого вызова CLI) — БЕЗ копии в Postgres,
  БЕЗ синка. `services/hermes_chat.py`: stdlib `sqlite3` `file:…?mode=ro`+`query_only`, из роутов через
  `asyncio.to_thread`; `list_sessions` (свежие сверху) / `get_messages` (хвост сессии, курсор `before_id`,
  `has_more`, фильтр `session_meta`, парсинг `tool_calls`, `reasoning`). Файла нет / схема уехала (внутренняя
  для Hermes 0.18) → мягкий `unavailable` (заглушка на фронте), не 500. Роуты `api/v1/admin_chat.py`:
  `GET /admin/chat/sessions`, `GET /admin/chat/sessions/{sid}/messages?before_id=&limit=` (404 на чужой sid).
  «Время редактирования» отсутствует — Hermes его не хранит.
- **cron-view** — экран «Расписание»: cron-задачи агента ТОЛЬКО для просмотра (мутациями владеет нативный
  `cronjob`-тул Hermes, см. модуль hermes). `services/hermes_cron.py` читает `jobs.json` с общего тома read-only
  (plain JSON, 1 ретрай при гонке temp+rename gateway, нет файла/битый → `unavailable`): `list_jobs` (нормализация
  schedule interval|cron|once + `friendly` RU + статусы next/last_run/last_error) / `job_runs` (история = cron-сессии
  из state.db по префиксу `title LIKE '<name> %'` → линк в «Админ-чат»). Роуты `api/v1/admin_cron.py`:
  `GET /admin/cron/jobs`, `GET /admin/cron/jobs/{name}/runs` (404 если задачи нет). Путь — `HERMES_CRON_DIR`.
- **indexing** — RAG-векторизация для семантического поиска и ДЕДУПА (чтобы агент не предлагал одну
  новость повторно). **TITLE-ONLY**: у новостей (`messages`) и постов (`posts`) векторизуем только
  ЗАГОЛОВОК (минимум данных/нагрузки на API) — 1 точка на запись. Фоновый воркер (`app/tasks/indexing.py`,
  Procrastinate periodic раз в минуту, отдельный контейнер `worker`) индексирует записи, у которых нет
  индекса под текущую модель. **Отслеживание — набор `indexed_by`** (миграция 0023, JSONB `[provider:model]`
  на `messages` и `posts`): «нужно (пере)индексировать» = текущего ключа НЕТ в наборе → смена модели =
  новый ключ = переиндекс всего; смена туда-обратно НЕ дублирует (ключ уже в наборе); частичная
  индексация под старую модель гасится сама (периодик под текущую). Постам добавлена колонка `title`
  (из заголовка главного источника в `create_post`). Эмбеддинг — `services/embeddings.py`:
  **стабильный основной провайдер** `primary_provider(category="embedding")` (по позиции, БЕЗ quota-ротации —
  кулдаун не меняет модель-владельца коллекции; общий для индексации и поиска) → OpenAI-совместимый
  `/embeddings` (+`extra_params`, напр. `encoding_format='float'` для строгого vLLM за LiteLLM).
  Хранилище — `services/vector_store.py` (qdrant-client 1.14+ `query_points`; адрес `qdrant:6333` хардкодом;
  **коллекция на (provider,model,dims)** `collection_name`; точка payload `{obj_type: message|post, obj_id}`).
  Гибрид-поиск `services/news_search.py`: `search_messages`/`search_posts` (ilike ∪ вектор по заголовкам,
  вектор первым, актуальный статус из БД; нет провайдера / кулдаун / Qdrant → **ilike-фолбэк**). MCP:
  `get_pending`/`get_posted` (`query=` → поиск новостей), `find_posts` (гибрид по постам, черновики+
  опубликованные — дедуп перед черновиком). История — таблица `indexing_runs` (своя проекция); read-обзор
  `services/index_status.py`, роут `GET /admin/indexing`, ручной запуск `POST /admin/indexing/run` (defer в
  очередь, тот же lock). Экран «Индексация». Черновик по id — MCP-тул `get_draft` (форма как
  `get_latest_draft`, но по draft_id; `get_latest_draft` остаётся только-последним).
- **frontend-admin** — Next.js. **Деталки с URL**: страницы feed/posts/model/tools лежат в optional
  catch-all (`[[...id]]/page.tsx`), модалка ↔ `/feed/{uuid}` через `history.pushState` + `usePathname`
  (`lib/use-dialog-route.ts`, БЕЗ ремоунта → SSE живёт; выбранный объект деривируется из списка;
  инвариант: при удалении сначала `close()`, потом убирать из списка). Экраны:
  **Лайв-лента** (SSE + `period`; 4 статуса, inline-смена — `StatusSelect` (pill→dropdown, оптимистичный
  PATCH; меню = зеркало серверной `MANUAL_TRANSITIONS`); фильтры статус/источник — СЕРВЕРНЫЕ
  (`?status=&channel=`, смена = перезагрузка; опции каналов — `/admin/messages/channels`; live-вставки
  гейтит клиентский предикат); «Открыть в источнике»), Аккаунты (+ бандл, кнопка «Переподключить» =
  `api.reconnectAccount` → статус-пилюля `reconnecting`),
  **Источники** (`ui/ExpandingSearch` → серверный `?q=`, inline-правка title/url — `ui/InlineEdit`, Pagination),
  **Публикации** (табы; `PostSources` — источники списком/dropdown; удаление (полное) и правка текста
  в `PostDialog`), **Модель** (компактный `model/ProviderRow` + деталка `model/ProviderDetailDialog`
  с секциями Модель/Подключение/Состояние/Тест — `model/ProviderTest` = живой тест с ответом модели),
  **Использование** (`app/usage/[[...id]]/page.tsx` — дашборд токенов/запросов по провайдерам в стиле Modernize:
  stat-карточки, «Токены по времени» = **stacked AREA с градиентом на shadcn Charts / Recharts v3**
  (`ui/chart.tsx` из реестра shadcn new-york-v4; ApexCharts ВЫПИЛЕН — на 2-7 точках бары выглядели
  пусто, area с плавной кривой читается; ключи серий санитизированы `p0..pN` — label идёт в CSS-вар
  `--color-<key>`) + «Доля за период» ПРОСТОЙ ТАБЛИЦЕЙ провайдер→токены+% (донаты и дублирующие
  чарты владельцу не нравятся — не использовать); сводка на отображении МЕРДЖИТСЯ по label
  (пересозданный провайдер = другой provider_id, иначе дубль-карточки); таблица последних запросов
  с клиентской `Pagination` (бэк отдаёт `recent_limit=200`); период — тот же `TimeRangePicker`,
  свитч «служебные» добавляет test/probe; **КЛИК по строке → `usage/UsageDetailDialog`** (`/usage/{id}`,
  `useDialogRoute`, `NotFoundDialog` при битом URL): мета + `error_detail` + тела запроса/ответа через
  `ui/CodeBlock` (pretty-JSON, тела только у ошибок; иконка `FileText` у строк `has_bodies`)),
  **Админ-чат** (`app/chat/[[...id]]/page.tsx` — 2 панели как в TG: слева список сессий (бейдж TG/cron,
  время, счётчик), справа баблы (владелец справа `bg-accent`, Hermes слева `bg-bg-tertiary`), разделители
  дней, «Показать раньше» `before_id`, длинный текст сворачивается; тумблер «служебные» — tool-вызовы/
  результаты + reasoning компактными center-вставками через `ui/CodeBlock`; выбранная сессия ↔ URL
  `useDialogRoute("/chat")`; БЕЗ лайва — «Обновить»),
  **Расписание** (`app/cron/[[...id]]/page.tsx` — ТОЛЬКО просмотр; правка — через чат с ботом. **Индекс = простой
  список** (задача / расписание `friendly` / следующий прогон), клик по строке → `/cron/{name}` (`useDialogRoute`)
  → **деталка-карточка** (`CronDetailDialog`): шапка имя+статус (активна/пауза)+`friendly`+«▶ через N», блоки
  триггер↓промпт↓доставка, последний прогон (✓/✗+last_error), «История прогонов» → `<Link href="/chat/{session_id}">`.
  **Промпт в деталке раскрыт ЦЕЛИКОМ** (`<pre>` во всю высоту текста + copy, НЕ сворачивающийся CodeBlock). Без лайва),
  **Персона** (`app/soul/page.tsx` — плоская, редактор SOUL.md: моноширинный `<textarea>` + счётчик `N/20000` +
  плашка «применится со следующей сессии» + кнопка «Сохранить» (disabled без изменений/пусто/над лимитом). Ниже —
  «История версий»: бейдж автора Владелец/Агент, относительное время, char_count, note; строка раскрывается в текст
  версии (lazy `GET /versions/{id}`) + кнопка «Откатить» (confirm → `POST /revert`). unavailable-заглушка. Правку
  делают И владелец здесь, И агент из чата — обе видны в истории. У постов на «Публикациях» — `summary`+чипы `topics`),
  **Провайдеры** (роут остался `/model`; **три независимые вкладки Текстовые/Эмбеддинг/Распознавание речи** —
  `ui/tabs` (rounded-with-icons, originui: пилюли по центру, активная = бренд-азур `bg-primary`)+`scroll-area`,
  активная вкладка в URL `?tab=embedding|speech` через history; список фильтруется по `category`; у КАЖДОЙ
  вкладки своя цепочка основной→фолбэки (роли+reorder на всех, роль считает сервер per-category); бейджи
  роли/статуса/«нет модели» — ЕДИНЫЙ `ui/Pill` (тон=семантика, размер/форма из одного места); НЕТ импорта/
  clone — вкладки независимы, каждая заводит провайдера напрямую; форма добавления (`ProviderEditor`, единый
  компонент) — контролы фикс-высоты h-9 + метки в одну строку (не «пляшут»);
  **модель — ТОЛЬКО выбор из подтянутого списка** (`ui/SearchSelect`, свободного ввода нет; без валидного
  ключа список пуст → поле `disabled`/затемнено; `SearchSelect` сбрасывает поиск/подсветку только на фронте
  открытия — иначе тик кулдауна прокручивал список); **ключ — inline-сохранение** (blur/Enter, без кнопки);
  **reasoning-дропдаун только у chat** (у embedding/speech неприменим); **единая «Проверка»** (`ProviderTest`,
  одна кнопка = тест модели + лимиты; chat=вопрос модели, embedding=вектор `/embeddings`; ошибки — в тост
  `lib/toast`, НЕ инлайн; текст ошибки не дублируется в блоке квоты); модалка провайдера грузит модели ИЗ КЭША мгновенно
  (`providerModels`) + фоновый `refreshProviderModels`);
  добавление провайдера = выбор ТИПА из `GET /admin/llm-provider-types` (список типов ФИЛЬТРУЕТСЯ по
  `ProviderTypeInfo.categories` под вкладку: embedding — gemini/openrouter/ollama/openai_compat; speech —
  groq/openai_compat); per-type поля, автозагрузка моделей после «тип+ключ» через
  `POST /llm-provider-types/{type}/models` (Ollama — сразу, +категория вкладки), JSON-доп-параметры —
  `model/ExtraParamsField` с зеркальной валидацией PROTECTED_BODY_KEYS), **Инструменты** (`ToolDetailDialog` + свёрнутый блок исходника тула),
  **Индексация** (`app/indexing/page.tsx` — плоская read-only: stat-карточки (embedding-модель/провайдер,
  Qdrant online/offline, бэклог, коллекция) + таблица истории прогонов индексатора из `indexing_runs`
  (статус ok/пропущено/ошибка — `ui/Pill`, длительность, проиндексировано/чанки, модель, error); `GET /admin/indexing`).
  **Общий `ui/CodeBlock`** (collapse+copy+`pre`) — исходник тула, тела запросов /usage, вставки чата.
  Навигация — `components/Sidebar.tsx` (`NAV`).
  **Уведомления — ЕДИНАЯ система тостов**: `lib/toast.ts` (`toast.error/warning/success/info`, модульный
  store без провайдеров) + `ui/Toaster.tsx` в корневом layout — всплывашки в правом нижнем углу, ПО ОДНОЙ
  на событие, автозакрытие 4с/8с. Страничных error-баннеров НЕТ — новые ошибки/события кидай через `toast.*`
  (inline остаются только форменные ошибки рядом с полем, напр. сохранение в PostDialog).

Картинки от владельца из чата — общий volume `tgchan_owner_images` (hermes пишет входящие фото в
`/root/.hermes/cache/images`, mcp читает из `/owner_images`, `OWNER_IMAGES_DIR`). Тул `latest_owner_image`
отдаёт свежую → её `media_path` идёт в `publish`/`edit_post` (владелец прислал фото → поставить в пост).
Модель видит присланное фото только как vision-описание, реальный файл — только через этот тул.

Загруженные бандлы — общий volume `tgchan_bundles` (`BUNDLES_DIR=/bundles`): backend пишет, listener читает.

Переписка Hermes — общий volume `tgchan_hermes_state`: `state.db` (`HERMES_STATE_DB=/hermes-state/state.db`,
переписка/сессии — админ-чат), `cron/jobs.json` (`HERMES_CRON_DIR=/hermes-state/cron`, расписание — экран
«Расписание») И `SOUL.md` (`HERMES_SOUL_PATH=/hermes-state/SOUL.md`, персона — экран «Персона»; рендерится
first-run-only, дальше правится владельцем/агентом). Все три — симлинки из `~/.hermes/…` в entrypoint; hermes
грузит их, backend читает read-only, а SOUL.md — И правит (веб + mcp тул edit_soul, том смонтирован в mcp rw).
Том rw (SQLite-WAL читателю нужен write на `-shm`; state.db открывается `mode=ro`).

Подробности модулей → `.claude/docs/modules/*` (создаётся через `/docs-init`).

## Инвариант: прокси аккаунта

Прокси — опциональный (`use_proxy`). Если включён — коннект ТОЛЬКО через прокси бандла, без
silent-fallback. Тип в бандле — int (PySocks: 1=socks4, 2=socks5, 3=http; у текущего аккаунта
реально socks5), override — `PROXY_TYPE`. Сейчас `USE_PROXY=false` (прокси протух, риск принят).
Секреты `parse_tg/` не коммитятся.

## Первичные ключи

Проект **на UUID** (новый, с чистого листа): все `id` (PK и FK) — **UUIDv7** (`uuid6.uuid7`,
app-side, т.к. Postgres 16 не имеет нативной `uuidv7()`). Integer PK запрещены.

### Базовый образ

Отсутствует — проект не использует пред-собранный base image для кэша зависимостей.
