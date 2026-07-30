#!/bin/bash
set -euo pipefail

log(){ echo "[hermes-init] $*"; }

HERMES_INSTANCE="${HERMES_INSTANCE:-}"
case "$HERMES_INSTANCE" in
  personal|editorial) ;;
  *) log "FATAL: HERMES_INSTANCE must be personal or editorial"; exit 1 ;;
esac

export HERMES_HOME="${HERMES_HOME:-/var/lib/hermes}"
mkdir -p "$HERMES_HOME"

STATE_ARGS=(
  --instance "$HERMES_INSTANCE"
  --home "$HERMES_HOME"
  --seed-soul "/opt/hermes/SOUL.${HERMES_INSTANCE}.md"
)
if [ "$HERMES_INSTANCE" = "editorial" ] && [ -d /legacy-hermes-state ]; then
  STATE_ARGS+=(--legacy-home /legacy-hermes-state)
fi
python3 /opt/hermes/state_init.py "${STATE_ARGS[@]}"

python3 /opt/hermes/skill_guard.py \
  --local "$HERMES_HOME/skills" \
  --repo /opt/hermes/editorial-skills

MCP_URL="${MCP_URL:-http://mcp-personal:9000/mcp}"
PROXY_URL="${BACKEND_URL:-http://backend:8000}/llmproxy/v1"
CFG="$HERMES_HOME/config.yaml"

export STT_OPENAI_BASE_URL="$PROXY_URL"
if [[ "$HERMES_INSTANCE" == "personal" ]]; then
  export VOICE_TOOLS_OPENAI_KEY="${PERSONAL_MCP_TOKEN:-}"
else
  export VOICE_TOOLS_OPENAI_KEY="${EDITORIAL_INTERACTIVE_MCP_TOKEN:-}"
fi

python3 /opt/hermes/configure.py \
  --instance "$HERMES_INSTANCE" \
  --config "$CFG" \
  --mcp-url "$MCP_URL" \
  --proxy-url "$PROXY_URL"

if [ "$HERMES_INSTANCE" = "personal" ]; then
  export HERMES_REQUIRED_MCP_SERVERS="${HERMES_REQUIRED_MCP_SERVERS:-personal}"
  export HERMES_REQUIRED_PLATFORMS="${HERMES_REQUIRED_PLATFORMS:-telegram,cron}"
else
  export HERMES_REQUIRED_MCP_SERVERS="${HERMES_REQUIRED_MCP_SERVERS:-editorial-interactive,editorial-cron}"
  export HERMES_REQUIRED_PLATFORMS="${HERMES_REQUIRED_PLATFORMS:-telegram,cron}"
fi
if ! python3 /opt/hermes/runtime_check.py "$CFG"; then
  log "FATAL: runtime/config contract failed; gateway не запускается"
  exit 1
fi

if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  log "Telegram включён для instance=$HERMES_INSTANCE"
else
  log "Telegram token отсутствует; gateway запустится без Telegram platform"
fi

while IFS= read -r server; do
  [ -n "$server" ] || continue
  hermes mcp test "$server" </dev/null >/dev/null 2>&1 \
    && log "MCP $server доступен" \
    || log "WARN: MCP $server пока недоступен"
done < <(printf '%s\n' "$HERMES_REQUIRED_MCP_SERVERS" | tr ',' '\n')

job_exists() {
  hermes cron list --all 2>/dev/null | grep -Fq "$1"
}

sync_cron_job() {
  local name="$1" schedule="$2" prompt_path="$3" skill="$4"
  local prompt
  prompt="$(<"$prompt_path")"
  if job_exists "$name"; then
    hermes cron edit "$name" --schedule "$schedule" --prompt "$prompt" --skill "$skill" \
      --deliver local
  else
    hermes cron create "$schedule" "$prompt" --name "$name" --skill "$skill" \
      --deliver local
  fi
  hermes cron resume "$name" >/dev/null 2>&1 || true
  log "cron $name активен ($schedule, skill=$skill)"
}

pause_cron_job() {
  local name="$1"
  if job_exists "$name"; then
    hermes cron pause "$name" >/dev/null 2>&1 || true
    log "cron $name приостановлен"
  fi
}

if [ "$HERMES_INSTANCE" = "personal" ]; then
  if [ "${MAIL_HYGIENE_ENABLED:-false}" = "true" ]; then
    sync_cron_job \
      "mail-hygiene" "${MAIL_HYGIENE_SCHEDULE:-0 9 * * 1}" \
      /opt/hermes/mail-prompt.txt "personal-mail-hygiene"
  else
    pause_cron_job "mail-hygiene"
    log "недельный разбор почты выключен (MAIL_HYGIENE_ENABLED=${MAIL_HYGIENE_ENABLED:-false})"
  fi
fi

if [ "$HERMES_INSTANCE" = "editorial" ]; then
  if [ "${EDITORIAL_CRON_ENABLED:-true}" = "true" ] && [ -n "${TG_TARGET_CHANNEL:-}" ]; then
    sync_cron_job \
      "tgchan-pipeline" "${TG_PIPELINE_SCHEDULE:-0 * * * *}" \
      /opt/hermes/pipeline-prompt.txt "news-autopublisher"
    if [ -n "${TG_RETRO_SCHEDULE:-}" ]; then
      sync_cron_job \
        "tgchan-retro" "$TG_RETRO_SCHEDULE" \
        /opt/hermes/retro-prompt.txt "retro-post-writer"
    else
      pause_cron_job "tgchan-retro"
    fi
  else
    pause_cron_job "tgchan-pipeline"
    pause_cron_job "tgchan-retro"
    log "editorial cron выключен (EDITORIAL_CRON_ENABLED=${EDITORIAL_CRON_ENABLED:-true})"
  fi
fi

log "запускаю gateway instance=$HERMES_INSTANCE (foreground)…"
exec hermes gateway run
