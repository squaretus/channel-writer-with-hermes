FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Зависимости (зеркалят pyproject [tool.poetry.dependencies]).
RUN pip install \
    "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "sqlalchemy[asyncio]>=2.0,<3" \
    "asyncpg>=0.30,<1" "alembic>=1.13,<2" "pydantic-settings>=2.6,<3" \
    "telethon>=1.36,<2" "python-socks[asyncio]>=2.4,<3" "python-multipart>=0.0.12,<1" \
    "mcp>=1.12,<2" "httpx>=0.28,<1" "feedparser>=6.0,<7" "trafilatura>=1.12,<2" uuid6 \
    "playwright>=1.48,<2" "procrastinate>=3.0,<4" "qdrant-client>=1.12,<2" \
    "psycopg[binary]>=3.1,<4"
# playwright — тонкий CDP-КЛИЕНТ для read_url (коннект к сервису cloak по connect_over_cdp).
# НЕ запускаем `playwright install` — локальный Chromium не нужен, браузер живёт в контейнере cloak.

COPY . .

EXPOSE 8000
# Команда переопределяется в docker-compose (backend: миграции+uvicorn; listener: python listener_main.py)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
