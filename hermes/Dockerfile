FROM python:3.11-slim

ENV HERMES_HOME=/root/.hermes \
    DEBIAN_FRONTEND=noninteractive \
    PATH="/root/.local/bin:/usr/local/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
      curl git ca-certificates bash procps jq xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv pyyaml

# Установка Hermes Agent (не интерактивно — stdin не tty; без Playwright-браузера).
RUN curl -fsSL https://hermes-agent.nousresearch.com/install.sh -o /tmp/install.sh \
    && bash /tmp/install.sh --skip-setup --skip-browser \
    && rm -f /tmp/install.sh

# Бесплатный веб-поиск (DuckDuckGo, без ключа) — пакет ddgs в venv Hermes (на uv, без pip внутри).
# Агент ищет первоисточник и контекст под богатый пост (web.search_backend=ddgs — в entrypoint).
RUN uv pip install --python /usr/local/lib/hermes-agent/venv/bin/python ddgs

COPY SOUL.md /opt/hermes/SOUL.md
COPY pipeline-prompt.txt /opt/hermes/pipeline-prompt.txt
COPY retro-prompt.txt /opt/hermes/retro-prompt.txt
COPY skills /opt/hermes/skills
COPY sync-model.sh /opt/hermes/sync-model.sh
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh /opt/hermes/sync-model.sh

ENTRYPOINT ["/entrypoint.sh"]
