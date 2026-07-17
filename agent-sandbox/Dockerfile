FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git ripgrep \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir mcp==1.28.1 pytest==8.4.2

RUN groupadd --gid 20000 workspace \
    && groupadd --gid 20001 sandboxctl \
    && useradd --uid 10001 --gid 20001 --groups 20000 --no-create-home sandbox \
    && useradd --uid 10002 --gid 20000 --no-create-home workload \
    && mkdir -p /app /workspace /run/sandbox /var/lib/sandbox \
    && chown 10002:20000 /workspace \
    && chmod 2770 /workspace \
    && chown root:20001 /run/sandbox \
    && chmod 0770 /run/sandbox \
    && chown 10001:20001 /var/lib/sandbox

COPY . /app
WORKDIR /app

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
