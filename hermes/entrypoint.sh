#!/bin/bash
set -uo pipefail
log(){ echo "[hermes-init] $*"; }
export HERMES_HOME="${HERMES_HOME:-/root/.hermes}"
mkdir -p "$HERMES_HOME"

if [ -d /hermes-state ]; then
  if [ -f "$HERMES_HOME/state.db" ] && [ ! -L "$HERMES_HOME/state.db" ] && [ ! -f /hermes-state/state.db ]; then
    mv "$HERMES_HOME"/state.db* /hermes-state/ 2>/dev/null || true
  fi
  rm -f "$HERMES_HOME/state.db" "$HERMES_HOME/state.db-wal" "$HERMES_HOME/state.db-shm"
  ln -s /hermes-state/state.db "$HERMES_HOME/state.db"

  if [ -d "$HERMES_HOME/cron" ] && [ ! -L "$HERMES_HOME/cron" ] && [ ! -d /hermes-state/cron ]; then
    mv "$HERMES_HOME/cron" /hermes-state/cron 2>/dev/null || true
  fi
  mkdir -p /hermes-state/cron
  rm -rf "$HERMES_HOME/cron"
  ln -s /hermes-state/cron "$HERMES_HOME/cron"

  if [ ! -L "$HERMES_HOME/SOUL.md" ]; then
    rm -f "$HERMES_HOME/SOUL.md"
    ln -s /hermes-state/SOUL.md "$HERMES_HOME/SOUL.md"
  fi
  # SOUL.md: истина — РЕПОЗИТОРИЙ. Раскатываем репозиторную версию на каждом старте, как скиллы.
  # Раньше сидили first-run-only (по факту существования файла на томе) — и правки в репозитории не
  # доезжали до контейнера НИКОГДА: на проде остался SOUL со ссылкой на несуществующий скилл.
  # Правки владельца (веб) и агента (edit_soul) живут до рестарта; их история и откат — в
  # `soul_versions`, плюс бэкап последней активной версии кладём рядом на том.
  if [ -f /opt/hermes/SOUL.md ]; then
    if [ -s /hermes-state/SOUL.md ]; then
      cp /hermes-state/SOUL.md /hermes-state/SOUL.md.bak
    fi
    sed "s|__TARGET_CHANNEL__|${TG_TARGET_CHANNEL:-}|g" /opt/hermes/SOUL.md > /hermes-state/SOUL.md \
      && log "SOUL.md раскатан из репозитория (target=${TG_TARGET_CHANNEL:-—}); прошлая версия → SOUL.md.bak"
  fi
fi

MCP_URL="${MCP_URL:-http://mcp:9000/mcp}"
PROXY_URL="${BACKEND_URL:-http://backend:8000}/llmproxy/v1"
log(){ echo "[hermes-init] $*"; }
log "модель → прокси $PROXY_URL (провайдеры/ключи/reasoning — в прокси); mcp=$MCP_URL"

hermes config set model.provider custom       || log "WARN: model.provider"
hermes config set model.base_url "$PROXY_URL"  || log "WARN: model.base_url"
hermes config set model.default custom/router  || log "WARN: model.default"
hermes config set model.api_key proxy          || true
hermes config set model.context_length "${MODEL_CONTEXT_LENGTH:-65536}" || true
hermes config set agent.max_turns 40   || true
hermes config set api_max_retries 2    || true
hermes config set web.search_backend searxng || true
hermes config set clarify_timeout "${CLARIFY_TIMEOUT:-21600}" || true
hermes config set cron.wrap_response false || true

# STT: голосовые в TG транскрибируются нашим прокси (provider=openai → тот же backend, что и chat).
# Реальную speech-модель/ключ диктует прокси из админки; STT_OPENAI_MODEL — заглушка. Нет speech-
# провайдера → прокси отдаёт 503 (фолбэка нет). export до exec — env-override переживает gateway.
if [ "${STT_ENABLED:-true}" = "true" ]; then
  hermes config set stt.enabled true || log "WARN: stt.enabled"
  hermes config set stt.provider openai || true
  hermes config set stt.openai.model "${STT_OPENAI_MODEL:-whisper-1}" || true
  export STT_OPENAI_MODEL="${STT_OPENAI_MODEL:-whisper-1}"   # env-override (док. Hermes), дублирует config
  export STT_OPENAI_BASE_URL="$PROXY_URL"
  export VOICE_TOOLS_OPENAI_KEY="proxy"   # прокси игнорит входящий ключ (модель/ключ — из админки)
  log "STT включён → $STT_OPENAI_BASE_URL (speech-провайдер выбирает прокси)"
else
  hermes config set stt.enabled false || true
  log "STT выключен (STT_ENABLED=false)"
fi

if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  hermes config set TELEGRAM_BOT_TOKEN "$TELEGRAM_BOT_TOKEN" || log "WARN: tg token"
  [ -n "${TELEGRAM_ALLOWED_USERS:-}" ] && hermes config set TELEGRAM_ALLOWED_USERS "$TELEGRAM_ALLOWED_USERS" || true
  [ -n "${TELEGRAM_HOME_CHANNEL:-}" ]  && hermes config set TELEGRAM_HOME_CHANNEL "$TELEGRAM_HOME_CHANNEL"   || true
  [ -n "${TELEGRAM_FALLBACK_IPS:-}" ]  && hermes config set TELEGRAM_FALLBACK_IPS "$TELEGRAM_FALLBACK_IPS"   || true
  log "Telegram включён (allowlist=${TELEGRAM_ALLOWED_USERS:-—} home=${TELEGRAM_HOME_CHANNEL:-—} fallback=${TELEGRAM_FALLBACK_IPS:-—})"
fi

if [ -d /opt/hermes/skills ]; then
  mkdir -p "$HERMES_HOME/skills"
  for d in /opt/hermes/skills/*; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    rm -rf "$HERMES_HOME/skills/$name"
    cp -R "$d" "$HERMES_HOME/skills/$name"
  done
  log "project skills synced from /opt/hermes/skills"
fi

CFG="$(hermes config path 2>/dev/null | tr -d '[:space:]')"
case "$CFG" in *.yaml|*.yml) ;; *) CFG="$HERMES_HOME/config.yaml" ;; esac
log "config.yaml = $CFG"
MCP_URL="$MCP_URL" CFG="$CFG" python3 - <<'PY' || log "WARN: mcp inject"
import os, yaml
path, url = os.environ["CFG"], os.environ["MCP_URL"]
AUTOPUBLISH_TOOLS = [
    "editorial_feed",
    "get_pending",
    "get_archive",
    "recent_posts",
    "read_message",
    "web_search",
    "read_url",
    "publish_researched_post",
]
data = {}
if os.path.exists(path):
    with open(path) as f:
        data = yaml.safe_load(f) or {}
data.setdefault("mcp_servers", {})["tgchan"] = {
    "url": url,
    "tools": {"prompts": False, "resources": False},
}
data["mcp_servers"]["tgchan-autopublisher"] = {
    "url": url,
    "tools": {
        "include": AUTOPUBLISH_TOOLS,
        "prompts": False,
        "resources": False,
    },
}
platform_toolsets = data.setdefault("platform_toolsets", {})
platform_toolsets["cron"] = ["tgchan-autopublisher"]
platform_toolsets["telegram"] = ["tgchan", "skills", "clarify", "cronjob"]
data.setdefault("tools", {})["tool_search"] = {
    "enabled": os.environ.get("TOOL_SEARCH_MODE", "auto"),
    "threshold_pct": 10,
}
data["fallback_providers"] = []
data.setdefault("agent", {})["disabled_toolsets"] = [
    "terminal", "code_execution", "browser", "browser-cdp", "file", "kanban",
    "x_search", "computer_use", "homeassistant", "project", "memory", "todo",
    "session_search", "delegation", "image_gen", "video_gen", "video", "vision", "tts",
    "feishu_drive", "feishu_doc", "discord", "discord_admin", "web",
]
with open(path, "w") as f:
    yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
print("[hermes-init] mcp_servers.tgchan =", url,
      "| cron MCP allowlist = tgchan-autopublisher | disabled_toolsets применён | tool_search =",
      data["tools"]["tool_search"]["enabled"])
PY

log "=== mcp test tgchan ==="; hermes mcp test tgchan 2>&1 | head -30 || true

sync_cron_job() {
  local name="$1" schedule="$2" prompt_path="$3" skill="$4"
  local prompt
  prompt="$(cat "$prompt_path")"

  if hermes cron list 2>/dev/null | grep -Fq "$name"; then
    hermes cron edit "$name" --schedule "$schedule" --prompt "$prompt" --skill "$skill" \
      --deliver local \
      && log "cron $name обновлён ($schedule, skill=$skill)" \
      || log "WARN: cron $name edit"
  else
    hermes cron create "$schedule" "$prompt" --name "$name" --skill "$skill" \
      --deliver local \
      && log "cron $name создан ($schedule, skill=$skill)" \
      || log "WARN: cron $name create"
  fi
}

if [ -n "${TG_TARGET_CHANNEL:-}" ]; then
  [ ! -f /opt/hermes/pipeline-prompt.txt ] || sync_cron_job \
    "tgchan-pipeline" "${TG_PIPELINE_SCHEDULE:-every 3h}" \
    /opt/hermes/pipeline-prompt.txt "news-autopublisher"
  [ ! -f /opt/hermes/retro-prompt.txt ] || sync_cron_job \
    "tgchan-retro" "${TG_RETRO_SCHEDULE:-every 24h}" \
    /opt/hermes/retro-prompt.txt "retro-post-writer"
fi

log "запускаю gateway (foreground)…"
exec hermes gateway run
