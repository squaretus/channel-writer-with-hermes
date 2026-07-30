FROM python:3.11-slim

ARG HERMES_VERSION=v2026.6.5
ARG HERMES_COMMIT=3c231eb3979ab9c57d5cd6d02f1d577a3b718b43
ARG HERMES_INSTALLER_SHA256=5562d544934751313f16c57ed3dd17b052600cd8fae9f6e6977bfc9ef1e72f38

ENV HERMES_HOME=/root/.hermes \
    HERMES_VERSION=${HERMES_VERSION} \
    HERMES_COMMIT=${HERMES_COMMIT} \
    DEBIAN_FRONTEND=noninteractive \
    PATH="/root/.local/bin:/usr/local/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
      curl git ca-certificates bash procps jq xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv pyyaml

RUN curl -fsSL \
      "https://raw.githubusercontent.com/NousResearch/hermes-agent/${HERMES_COMMIT}/scripts/install.sh" \
      -o /tmp/install.sh \
    && echo "${HERMES_INSTALLER_SHA256}  /tmp/install.sh" | sha256sum -c - \
    && bash /tmp/install.sh --skip-setup --skip-browser \
      --branch "${HERMES_VERSION}" --commit "${HERMES_COMMIT}" \
    && rm -f /tmp/install.sh

RUN uv pip install --python /usr/local/lib/hermes-agent/venv/bin/python ddgs

RUN mkdir -p /opt/hermes \
    && cp -a /root/.hermes/skills /opt/hermes/bundled-skills

COPY SOUL.personal.md /opt/hermes/SOUL.personal.md
COPY SOUL.editorial.md /opt/hermes/SOUL.editorial.md
COPY channel-profile.md /opt/hermes/channel-profile.md
COPY pipeline-prompt.txt /opt/hermes/pipeline-prompt.txt
COPY retro-prompt.txt /opt/hermes/retro-prompt.txt
COPY mail-prompt.txt /opt/hermes/mail-prompt.txt
COPY skills /opt/hermes/editorial-skills
COPY config /opt/hermes/config
COPY capabilities /opt/hermes/capabilities
COPY autonomous_jobs /opt/hermes/autonomous_jobs
COPY capability_manifest.py /opt/hermes/capability_manifest.py
COPY autonomous_job_manifest.py /opt/hermes/autonomous_job_manifest.py
COPY skill_guard.py /opt/hermes/skill_guard.py
COPY configure.py /opt/hermes/configure.py
COPY state_init.py /opt/hermes/state_init.py
COPY runtime_check.py /opt/hermes/runtime_check.py
COPY entrypoint.sh /entrypoint.sh
COPY entrypoint-personal.sh /entrypoint-personal.sh
COPY entrypoint-editorial.sh /entrypoint-editorial.sh
RUN chmod +x /entrypoint.sh /entrypoint-personal.sh /entrypoint-editorial.sh \
    && chmod -R a-w /opt/hermes/editorial-skills

ENTRYPOINT ["/entrypoint.sh"]
