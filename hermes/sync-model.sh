#!/bin/bash
# Синк-цикл модели: тянет desired-state (провайдеры/ключи/модель/фолбэки) из нашего backend
# и применяет в config.yaml Hermes БЕЗ рестарта (Hermes перечитывает модель на каждый прогон).
# Управление — из админки (таблица llm_providers). Применяет, только если revision изменился.
set -uo pipefail
BACKEND="${BACKEND_URL:-http://backend:8000}"
CFG="${HERMES_HOME:-/root/.hermes}/config.yaml"
STATE="${HERMES_HOME:-/root/.hermes}/.model_revision"
INTERVAL="${MODEL_SYNC_INTERVAL:-20}"
log(){ echo "[model-sync] $*"; }

apply() {
  # $1 — JSON agent-config (через env, т.к. stdin занят heredoc'ом). Применяем primary (model.*),
  # ключи всех провайдеров и fallback_providers.
  CFG="$CFG" AGENT_CONFIG="$1" python3 - <<'PY'
import json, os, subprocess, yaml
cfg_path = os.environ["CFG"]
data = json.loads(os.environ["AGENT_CONFIG"])
primary = data.get("primary")
fallbacks = data.get("fallbacks", [])

def cset(key, val):
    subprocess.run(["hermes", "config", "set", key, str(val)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# Ключи всех провайдеров (по выведенному имени env) — чтобы и primary, и фолбэки нашли ключ.
for p in ([primary] + fallbacks) if primary else fallbacks:
    if p.get("key_env") and p.get("api_key"):
        cset(p["key_env"], p["api_key"])

if primary:
    cset("model.provider", primary.get("provider", "custom"))
    cset("model.base_url", primary["base_url"])
    cset("model.default", f'{primary.get("provider","custom")}/{primary["model"]}')
    cset("model.api_key", primary["api_key"])
    if primary.get("max_tokens"):
        cset("model.max_tokens", primary["max_tokens"])

# fallback_providers пишем прямо в config.yaml (hermes fallback add — интерактивный).
conf = {}
if os.path.exists(cfg_path):
    with open(cfg_path) as f:
        conf = yaml.safe_load(f) or {}
def _fb(f):
    # api_key кладём ЯВНО: gateway грузит ~/.hermes/.env только при старте, а поллер пишет ключи
    # позже → host-derivation для фолбэка не сработала бы. custom поддерживает api_key + max_tokens.
    e = {"provider": f.get("provider", "custom"), "model": f["model"],
         "base_url": f["base_url"], "api_key": f["api_key"]}
    if f.get("max_tokens"):
        e["max_tokens"] = f["max_tokens"]
    return e

conf["fallback_providers"] = [_fb(f) for f in fallbacks]
with open(cfg_path, "w") as f:
    yaml.safe_dump(conf, f, sort_keys=False, allow_unicode=True)
print(f'[model-sync] primary={primary["model"] if primary else "—"} fallbacks={len(fallbacks)}')
PY
}

# Пересоздать cron-джобу пайплайна ПОД ТЕКУЩУЮ модель (snapshot совпадёт → guard дрейфа не сработает).
# Вызывается после apply, только если есть primary (иначе гнать пайплайн не на чем).
ensure_cron() {
  local has_primary
  has_primary="$(python3 -c 'import sys,json;print("1" if json.load(sys.stdin).get("primary") else "")' <<<"$1" 2>/dev/null)"
  [ -z "$has_primary" ] && return 0
  [ -z "${TG_TARGET_CHANNEL:-}" ] && return 0
  [ -f /opt/hermes/pipeline-prompt.txt ] || return 0
  local sched prompt old
  sched="${TG_PIPELINE_SCHEDULE:-every 3h}"
  prompt="$(cat /opt/hermes/pipeline-prompt.txt)"
  # снять старую джобу (её snapshot мог остаться на прежней модели)
  old="$(hermes cron list 2>/dev/null | grep -B1 tgchan-pipeline | grep -oE '[0-9a-f]{12}' | head -1)"
  [ -n "$old" ] && hermes cron delete "$old" >/dev/null 2>&1
  hermes cron create "$sched" "$prompt" --name tgchan-pipeline --deliver telegram >/dev/null 2>&1 \
    && log "cron tgchan-pipeline пересоздан под текущую модель ($sched)"
}

log "старт (backend=$BACKEND, каждые ${INTERVAL}с)"
while true; do
  RESP="$(curl -s -m 8 "$BACKEND/api/v1/admin/agent-config" 2>/dev/null)"
  if [ -n "$RESP" ]; then
    REV="$(echo "$RESP" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("revision",""))' 2>/dev/null)"
    LAST="$(cat "$STATE" 2>/dev/null || echo)"
    if [ -n "$REV" ] && [ "$REV" != "$LAST" ]; then
      if apply "$RESP"; then
        echo "$REV" > "$STATE"
        log "применён конфиг rev=$REV"
        ensure_cron "$RESP"
      else
        log "ошибка применения"
      fi
    fi
  fi
  sleep "$INTERVAL"
done
