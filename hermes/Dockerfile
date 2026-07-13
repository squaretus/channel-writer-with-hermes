FROM python:3.11-slim

ENV HERMES_HOME=/root/.hermes \
    DEBIAN_FRONTEND=noninteractive \
    PATH="/root/.local/bin:/usr/local/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
      curl git ca-certificates bash procps jq xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv pyyaml

RUN curl -fsSL https://hermes-agent.nousresearch.com/install.sh -o /tmp/install.sh \
    && bash /tmp/install.sh --skip-setup --skip-browser \
    && rm -f /tmp/install.sh

RUN uv pip install --python /usr/local/lib/hermes-agent/venv/bin/python ddgs

COPY SOUL.md /opt/hermes/SOUL.md
COPY pipeline-prompt.txt /opt/hermes/pipeline-prompt.txt
COPY retro-prompt.txt /opt/hermes/retro-prompt.txt
COPY skills /opt/hermes/skills
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
