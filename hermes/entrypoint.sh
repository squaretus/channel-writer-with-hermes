#!/bin/bash
# Инициализация Hermes в контейнере: модель (Groq по умолчанию, переключаемо через .env),
# наш MCP-сервер → config.yaml, затем фоновый gateway (тикает cron раз в 60с).
set -uo pipefail
export HERMES_HOME="${HERMES_HOME:-/root/.hermes}"
mkdir -p "$HERMES_HOME"

# state.db (переписка/сессии) → общий том /hermes-state: админ-чат читает его напрямую из backend,
# история переживает пересборки контейнера. Симлинк — ДО первого вызова hermes CLI (он создаёт файл).
# SQLite резолвит симлинки: -wal/-shm создаются рядом с целью, на томе.
if [ -d /hermes-state ]; then
  if [ -f "$HERMES_HOME/state.db" ] && [ ! -L "$HERMES_HOME/state.db" ] && [ ! -f /hermes-state/state.db ]; then
    mv "$HERMES_HOME"/state.db* /hermes-state/ 2>/dev/null || true
  fi
  rm -f "$HERMES_HOME/state.db" "$HERMES_HOME/state.db-wal" "$HERMES_HOME/state.db-shm"
  ln -s /hermes-state/state.db "$HERMES_HOME/state.db"

  # cron-конфиг (jobs.json) → тот же том: экран «Расписание» читает его read-only из backend.
  # Симлинк каталога — ДО первого `hermes cron` (он создаёт jobs.json). Персистентность на томе даёт
  # авторитет правкам агента из чата (нативный cronjob-тул) — они переживают рестарт (см. сидинг ниже).
  if [ -d "$HERMES_HOME/cron" ] && [ ! -L "$HERMES_HOME/cron" ] && [ ! -d /hermes-state/cron ]; then
    mv "$HERMES_HOME/cron" /hermes-state/cron 2>/dev/null || true
  fi
  mkdir -p /hermes-state/cron
  rm -rf "$HERMES_HOME/cron"
  ln -s /hermes-state/cron "$HERMES_HOME/cron"

  # SOUL.md (персона) → тот же том: экран «Персона» (backend) показывает и правит его, MCP-тул edit_soul
  # пишет его же файл, hermes грузит персону через этот симлинк. Рендер из запечённого шаблона — ТОЛЬКО при
  # первой инициализации тома (как cron .seeded): дальше авторитет у файла на томе → правки владельца/агента
  # переживают рестарт. Симлинк создаём ДО первого вызова hermes CLI (он собирает системный промпт из файла).
  if [ ! -L "$HERMES_HOME/SOUL.md" ]; then
    rm -f "$HERMES_HOME/SOUL.md"
    ln -s /hermes-state/SOUL.md "$HERMES_HOME/SOUL.md"
  fi
  if [ ! -e /hermes-state/SOUL.md ] && [ -f /opt/hermes/SOUL.md ]; then
    sed "s|__TARGET_CHANNEL__|${TG_TARGET_CHANNEL:-}|g" /opt/hermes/SOUL.md > /hermes-state/SOUL.md \
      && log "SOUL.md засеян на том (редактор канала, target=${TG_TARGET_CHANNEL:-—})"
  fi
fi

# Модель для Hermes ВСЕГДА — наш OpenAI-совместимый ПРОКСИ (backend /llmproxy/v1). Прокси сам выбирает
# реального провайдера (Gemini/OpenRouter/Groq) из таблицы llm_providers, собирает запрос по доке каждого
# (reasoning-параметры и т.п.) и делает quota-aware failover. Поэтому здесь конфиг СТАТИЧНЫЙ — никакого
# per-provider синка и никаких fallback_providers в Hermes.
MCP_URL="${MCP_URL:-http://mcp:9000/mcp}"
PROXY_URL="${BACKEND_URL:-http://backend:8000}/llmproxy/v1"
log(){ echo "[hermes-init] $*"; }
log "модель → прокси $PROXY_URL (провайдеры/ключи/reasoning — в прокси); mcp=$MCP_URL"

hermes config set model.provider custom       || log "WARN: model.provider"
hermes config set model.base_url "$PROXY_URL"  || log "WARN: model.base_url"
hermes config set model.default custom/router  || log "WARN: model.default"
hermes config set model.api_key proxy          || true   # прокси не проверяет ключ (роутит по БД)
hermes config set model.context_length "${MODEL_CONTEXT_LENGTH:-65536}" || true
hermes config set agent.max_turns 40   || true
# Reasoning-параметры чистит и выставляет ПРОКСИ по доке провайдера → в Hermes ничего не задаём.
hermes config set api_max_retries 2    || true
# Веб-поиск для ресёрча — наш self-hosted SearXNG (сосед-контейнер, SEARXNG_URL из compose).
# Надёжнее ddgs (без блокировок/капчи), ранжированные результаты из нескольких движков.
hermes config set web.search_backend searxng || true
# Одобрение поста кнопками: агент ждёт ответ владельца в личке до 6ч (дефолт 1ч мало — можно спать).
hermes config set clarify_timeout "${CLARIFY_TIMEOUT:-21600}" || true
# Чистая доставка cron в личку — без обёртки «Cronjob Response… To stop or manage this job».
hermes config set cron.wrap_response false || true

# Нативный Telegram: бот = интерфейс настройки (переписка) + постинг в home channel.
# DNS-пин api.telegram.org задан в compose (домен заблокирован по DNS в РФ, но IP живой).
if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  hermes config set TELEGRAM_BOT_TOKEN "$TELEGRAM_BOT_TOKEN" || log "WARN: tg token"
  [ -n "${TELEGRAM_ALLOWED_USERS:-}" ] && hermes config set TELEGRAM_ALLOWED_USERS "$TELEGRAM_ALLOWED_USERS" || true
  [ -n "${TELEGRAM_HOME_CHANNEL:-}" ]  && hermes config set TELEGRAM_HOME_CHANNEL "$TELEGRAM_HOME_CHANNEL"   || true
  # DoH тоже режется в РФ → даём Hermes явные IP Telegram (иначе адаптер виснет на discovery).
  [ -n "${TELEGRAM_FALLBACK_IPS:-}" ]  && hermes config set TELEGRAM_FALLBACK_IPS "$TELEGRAM_FALLBACK_IPS"   || true
  log "Telegram включён (allowlist=${TELEGRAM_ALLOWED_USERS:-—} home=${TELEGRAM_HOME_CHANNEL:-—} fallback=${TELEGRAM_FALLBACK_IPS:-—})"
fi

# SOUL (персона, ПЕРЕЗАПИСЫВАЕт дефолтный Hermes) теперь живёт на общем томе и рендерится first-run-only —
# см. блок симлинка выше (рядом с state.db/cron). Здесь его больше не трогаем, чтобы не затирать правки.

# Repo-managed skills: keep editorial workflows in skills instead of SOUL.md.
# Do not delete bundled/user skills; only overwrite the project-owned skill directories.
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

# Наш MCP-сервер (HTTP) → в реальный config.yaml.
CFG="$(hermes config path 2>/dev/null | tr -d '[:space:]')"
case "$CFG" in *.yaml|*.yml) ;; *) CFG="$HERMES_HOME/config.yaml" ;; esac
log "config.yaml = $CFG"
MCP_URL="$MCP_URL" CFG="$CFG" python3 - <<'PY' || log "WARN: mcp inject"
import os, yaml
path, url = os.environ["CFG"], os.environ["MCP_URL"]
data = {}
if os.path.exists(path):
    with open(path) as f:
        data = yaml.safe_load(f) or {}
# tools.prompts/resources=false: FastMCP декларирует capabilities prompts/resources даже пустыми →
# Hermes добавлял 4 служебных тула (list/get_prompt, list/read_resource) — лишние схемы в каждом запросе.
data.setdefault("mcp_servers", {})["tgchan"] = {
    "url": url,
    "tools": {"prompts": False, "resources": False},
}
# Tool Search (прогрессивное раскрытие тулов): вместо полных схем всех MCP-тулов модель видит три
# моста tool_search/tool_describe/tool_call и дочитывает описания по требованию. Режимы:
# on — всегда; auto — только когда схемы > threshold_pct окна (наши ~5% → auto не срабатывает); off.
data.setdefault("tools", {})["tool_search"] = {
    "enabled": os.environ.get("TOOL_SEARCH_MODE", "auto"),
    "threshold_pct": 10,
}
# Роутинг/фолбэк делает прокси → в Hermes цепочки нет.
data["fallback_providers"] = []
# Оставляем агенту ТОЛЬКО пайплайновые тулы: MCP tgchan (get_pending/set_status/publish) + clarify
# (одобрение кнопками). Всё прочее отключаем — иначе слабая модель уходит в terminal/код вместо пайплайна
# (и лишние схемы тулов раздувают контекст → лимиты провайдеров).
# ВАЖНО: cron/gateway читают agent.disabled_toolsets (вложенно), НЕ top-level.
# web ОТКЛЮЧЁН: нативный web-тулсет Hermes выкидывает рабочий web_search, но оставляет сломанный
# web_extract (SearXNG search-only) → путаница. Ресёрч делаем СВОИМИ MCP-тулами web_search + read_url.
# cronjob ВКЛЮЧЁН намеренно: владелец управляет расписанием из чата («поставь/измени/удали задачу»),
# нативный тул сам пишет jobs.json (верная схема/next_run_at/защита от инъекций). Tool Search держит его
# схему вне базового промпта. Во время cron-ПРОГОНОВ Hermes сам жёстко гасит cronjob → самопланирование
# только в живом чате владельца (желаемое). Экран «Расписание» читает jobs.json read-only.
data.setdefault("agent", {})["disabled_toolsets"] = [
    "terminal", "code_execution", "browser", "browser-cdp", "file", "kanban",
    "x_search", "computer_use", "homeassistant", "project", "memory", "todo",
    "session_search", "delegation", "image_gen", "video_gen", "video", "vision", "tts",
    "feishu_drive", "feishu_doc", "discord", "discord_admin", "web",
]
with open(path, "w") as f:
    yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
print("[hermes-init] mcp_servers.tgchan =", url,
      "| disabled_toolsets применён | tool_search =", data["tools"]["tool_search"]["enabled"])
PY

log "=== config show ==="; hermes config show 2>&1 | head -60 || true
log "=== mcp test tgchan ==="; hermes mcp test tgchan 2>&1 | head -30 || true

# Сидинг канонических джоб (pipeline/retro) — ТОЛЬКО при первой инициализации cron-тома.
# Раньше сидинг был идемпотентным по grep-имени на каждом старте. Но теперь cron персистентен на томе,
# и владелец правит расписание из чата (нативный cronjob-тул): если он удалит задачу, grep-сидинг откатил
# бы удаление на рестарте. Маркер .seeded даёт авторитет jobs.json на томе после первого запуска.
CRON_SEEDED="${HERMES_HOME}/cron/.seeded"
if [ ! -e "$CRON_SEEDED" ]; then
  # Cron-джоба пайплайна. Модель статична (custom/router → прокси) → snapshot джобы не «дрейфует».
  if [ -n "${TG_TARGET_CHANNEL:-}" ] && [ -f /opt/hermes/pipeline-prompt.txt ]; then
    if hermes cron list 2>/dev/null | grep -q "tgchan-pipeline"; then
      log "cron tgchan-pipeline уже есть"
    else
      hermes cron create "${TG_PIPELINE_SCHEDULE:-every 3h}" "$(cat /opt/hermes/pipeline-prompt.txt)" \
        --name tgchan-pipeline --deliver telegram \
        && log "cron tgchan-pipeline создан (${TG_PIPELINE_SCHEDULE:-every 3h})" || log "WARN: cron create"
    fi
  fi
  # Ретро-пайплайн: реже основного; берёт тему из АРХИВА (get_archive), постит только при свежем апдейте.
  if [ -n "${TG_TARGET_CHANNEL:-}" ] && [ -f /opt/hermes/retro-prompt.txt ]; then
    if hermes cron list 2>/dev/null | grep -q "tgchan-retro"; then
      log "cron tgchan-retro уже есть"
    else
      hermes cron create "${TG_RETRO_SCHEDULE:-every 24h}" "$(cat /opt/hermes/retro-prompt.txt)" \
        --name tgchan-retro --deliver telegram \
        && log "cron tgchan-retro создан (${TG_RETRO_SCHEDULE:-every 24h})" || log "WARN: cron retro create"
    fi
  fi
  touch "$CRON_SEEDED" 2>/dev/null || true
else
  log "cron уже засеян (маркер .seeded) — сидинг пропущен, авторитет у jobs.json на томе"
fi

log "запускаю gateway (foreground)…"
exec hermes gateway run
