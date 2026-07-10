# telegram-channel

Автономный контент-менеджер Telegram-канала. Личные TG-аккаунты **онлайн** (Telethon
event-listener, только чтение) собирают в реальном времени новости из подписанных каналов →
позже [Hermes Agent](https://github.com/nousresearch/hermes-agent) анализирует, ресёрчит в вебе,
ранжирует и постит через бота (и в Meta Threads). Оркестрация Hermes — его родной cron.

**Текущее состояние — Срез 1 (фундамент, до Hermes):** сбор в Postgres + админка с лайв-лентой
(SSE) и фильтром по дате + страница аккаунтов. Без Hermes/MCP/постинга — это следующие срезы.
Полный дизайн: `docs/superpowers/specs/2026-06-24-telegram-channel-platform-design.md`.

## Стек (равняется на blik-server)

- **backend/** — Python 3.12 · FastAPI · SQLAlchemy 2 async + asyncpg · PostgreSQL · Alembic · Poetry.
  Отдельный процесс `listener_main.py` — персистентные Telethon-listener'ы.
- **frontend/** — Next.js 15 + React 19 + Tailwind v4. Лайв — SSE (fetch-reader), фильтр — `period`.
- **Деплой — Docker**: `docker compose up -d --build` поднимает db + backend + listener + frontend
  одной командой; логи всех частей разом — `docker compose logs -f`.

## Структура

```
telegram-channel/
├── compose.yaml         весь стек (db+backend+listener+frontend); Dockerfile в backend/ и frontend/
├── .env / .env.example  переменные и порты (порты биндятся на 127.0.0.1)
├── backend/             FastAPI + listener (app/, alembic/, tests/, listener_main.py, check_session.py)
├── frontend/            Next.js админка (src/app/{feed,accounts}, src/lib)
├── deploy/nginx/        опциональный TLS reverse-proxy
├── parse_tg/            бандлы аккаунтов (СЕКРЕТЫ, в .gitignore)
└── docs/superpowers/    spec дизайна
```

---

## 🤖 Агентная инструкция запуска на сервере (Docker)

Выполняется агентом/человеком на чистом **Ubuntu 22.04/24.04** VPS. 8GB RAM хватает
(Hermes ходит во внешний LLM API). Всё в Docker — одна команда, логи всех частей вместе.

```bash
# 1. Docker
apt update && apt install -y docker.io docker-compose-plugin git
systemctl enable --now docker

# 2. Код проекта → /opt/telegram-channel (git clone <repo> или rsync с локали).
#    ВАЖНО: положить каталог parse_tg/ с бандлом аккаунта — это СЕКРЕТЫ, не в гит.
cd /opt/telegram-channel

# 3. Поднять весь стек (миграции гонит контейнер backend на старте)
docker compose up -d --build

# 4. Наблюдать
docker compose ps
docker compose logs -f                        # все части разом
docker compose logs -f listener               # [listener] online: … @username

# 5. Проверка
curl -s http://127.0.0.1:8000/api/v1/health   # {"status":"ok"}
docker compose run --rm backend python check_session.py   # OK: id=… @username, каналов: N
# Открыть http://<server-ip>:3000/ → Лайв-лента; включить Live; дождаться поста в канале.
```

Проверка результата: **Аккаунты** — аккаунт `online`; **Лайв-лента** при включённом Live — новые
сообщения из подписанных каналов появляются автоматически; фильтр по дате (`1h/24h/7d/…`) сужает выборку.

**Единственность процессов (защита от «двойного запуска»):** Docker Compose держит по одному
контейнеру на сервис; `listener` дополнительно берёт Postgres advisory-lock — второй экземпляр
сразу выходит. Двойного сбора одним аккаунтом не будет.

> TLS/один порт: nginx на хост (`deploy/nginx/tgchan.conf` → `127.0.0.1:3000` и `:8000`) или Caddy + `certbot`.
> **Hermes/MCP (Срез 2):** сервисы `mcp` и `hermes` добавляются в `compose.yaml` при интеграции.
> Локальная отладка Hermes с Ollama: `OPENAI_BASE_URL=http://host.docker.internal:11434/v1`; на сервере — внешний платный API.

---

## Локальная разработка

Всё в Docker (как на сервере):
```bash
docker compose up -d --build
docker compose logs -f
```

Гибридно (быстрый цикл natively, Postgres в докере на порту 5433 из `.env`):
```bash
docker compose up -d db
cd backend && python3 -m venv .venv && .venv/bin/pip install fastapi "uvicorn[standard]" \
   "sqlalchemy[asyncio]" asyncpg alembic pydantic-settings "telethon>=1.36,<2" \
   "python-socks[asyncio]" uuid6 pytest pytest-asyncio httpx
export DATABASE_URL='postgresql+asyncpg://tgchan:tgchan@localhost:5433/tgchan'
.venv/bin/alembic upgrade head && .venv/bin/python -m pytest -q
.venv/bin/uvicorn app.main:app --reload                # :8000
.venv/bin/python listener_main.py                      # отдельный терминал
cd ../frontend && npm install && npm run dev           # :3000 (проксирует /api → :8000)
```

## Ресурсы (под аренду VPS)

- Срез 1 (Postgres + FastAPI + listener + Next.js): ~1.5–2.5 GB → **8GB VPS с запасом**.
- Полная система с Hermes: 8GB хватает при **внешнем LLM API**; для локального 7–8B нужен 16GB+.

## Секреты

`parse_tg/` (creds, `.session`, tdata) и `backend/.env` (пароль БД, токены) — **никогда не коммитить**.
Прокси аккаунта протух — сейчас коннект без прокси (риск бана принят). Обновить прокси →
`parse_tg/<id>.json` поле `proxy`, затем `USE_PROXY=true` в `.env`.
