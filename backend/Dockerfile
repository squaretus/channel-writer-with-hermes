FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# curl — для healthcheck backend (GET /llmproxy/v1/models); мелкий, ставим в отдельном слое.
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# 1) Ранний слой зависимостей: кэшируется независимо от кода, пересобирается только при
#    изменении requirements.txt. Ставим в СИСТЕМНЫЙ site-packages (без venv) — иначе dev
#    bind-mount `./backend:/app` скрыл бы /app/.venv с пакетами.
COPY requirements.txt .
RUN pip install -r requirements.txt

# 2) Код — отдельным поздним слоем (частые правки не инвалидируют слой зависимостей).
COPY . .

# non-root: пользователь заведён, права на /app и на volume-точки выданы, чтобы свежие
# именованные тома наследовали владельца `app`.
# TODO(security): переключение на `USER app` пока отложено. Backend и mcp монтируют том
# tgchan_hermes_state в rw и делят его с контейнером hermes, который работает под root
# (его установщик завязан на /root/.hermes). Читатель state.db в WAL-режиме должен писать
# в файл -shm, а edit_soul (mcp) перезаписывает SOUL.md — оба файла создаются hermes'ом под
# root. При несовпадении uid (app=1000 vs root=0) это ломает инвариант «том hermes-state rw».
# Безопасный non-root требует единого uid во всех контейнерах, делящих тома (включая hermes),
# что выходит за рамки этой задачи. Frontend, у которого нет общих rw-томов, уже под non-root.
RUN useradd -m app \
    && mkdir -p /media /bundles /owner_images \
    && chown -R app:app /app /media /bundles /owner_images
# USER app

EXPOSE 8000
# Команда переопределяется в compose (backend: uvicorn; listener/mcp/worker — свои процессы;
# миграции — отдельный one-shot сервис `migrate`).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
