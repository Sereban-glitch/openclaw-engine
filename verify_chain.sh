#!/usr/bin/env bash
# verify_chain.sh — сквозная проверка связки: OpenClaw <- engine.py <- каналы.
# ------------------------------------------------------------
# Запускать на ноутбуке, где развёрнут движок:
#     bash verify_chain.sh
#
# Адреса можно переопределить переменными окружения:
#     EP=http://127.0.0.1:8010 BRIDGE=http://127.0.0.1:8000 \
#     PRIMARY=arena-bridge MODELS="arena-claude gemini-3.8-flash" bash verify_chain.sh
#
# Скрипт ничего не устанавливает и не меняет. Делает два живых тестовых
# запроса (без tools и с tools) — они тратят лимиты бесплатных каналов,
# но не деньги. Ключи в выводе маскируются.

set -u
EP="${EP:-http://127.0.0.1:8010}"
BRIDGE="${BRIDGE:-http://127.0.0.1:8000}"
UNIT="${UNIT:-openclaw-engine.service}"
PRIMARY="${PRIMARY:-arena-bridge}"
MODELS="${MODELS:-arena-claude arena-opus gemini-4-hydrogen gemini-3.8-flash}"
PASS=0; WARN=0; FAIL=0

ok()   { PASS=$((PASS+1)); printf '  [ OK ] %s\n' "$1"; }
warn() { WARN=$((WARN+1)); printf '  [WARN] %s\n' "$1"; }
bad()  { FAIL=$((FAIL+1)); printf '  [FAIL] %s\n' "$1"; }
line() { printf '\n== %s ==\n' "$1"; }
mask() { sed -E 's/(AIza|sk-|xai-|ghp_)[A-Za-z0-9_-]{6,}/\1***МАСКИРОВАН***/g'; }

# ---------- 1. служба ----------
line "1. Служба $UNIT (systemd --user)"
if systemctl --user is-active --quiet "$UNIT" 2>/dev/null; then
    ok "служба active"
else
    warn "служба не active (или движок запущен не через systemd): systemctl --user status $UNIT"
fi
ENVLINES=$(systemctl --user cat "$UNIT" 2>/dev/null | grep -E '^[[:space:]]*(Environment|EnvironmentFile)=' || true)
if [ -n "$ENVLINES" ]; then
    printf '%s\n' "$ENVLINES" | mask | sed 's/^/        /'
    ok "юнит передаёт переменные окружения (строки выше)"
else
    warn "в юните нет Environment=/EnvironmentFile= — тогда GEMINI_API_KEY служба НЕ видит: systemd не читает ~/.bashrc"
fi

# ---------- 2. движок ----------
line "2. Движок $EP"
H=$(curl -s --max-time 10 "$EP/healthz" 2>/dev/null || true)
case "$H" in
  *'"status": "ok"'*|*'"status":"ok"'*) ok "GET /healthz -> ok" ;;
  *) bad "GET /healthz не отвечает: ${H:-(пусто)}" ;;
esac
M=$(curl -s --max-time 10 "$EP/v1/models" 2>/dev/null || true)
if [ -n "$M" ]; then
    ok "GET /v1/models отвечает"
    for m in $MODELS; do
        case "$M" in *"$m"*) ;; *) warn "модель $m не объявлена в /v1/models — сверьте engine_config.json";; esac
    done
else
    bad "GET /v1/models не отвечает"
fi
# карта каналов из healthz: имя -> skip_for_tools
CHMAP=$(printf '%s' "$H" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
    for c in d.get("channels", []):
        tools = "skip" if c.get("skip_for_tools") else "tools-ok"
        nk = c.get("keys")
        print("%s\t%s\t%s" % (c.get("name"), tools,
                              ("ключей: %s" % nk) if nk is not None else ""))
except Exception:
    pass' 2>/dev/null || true)
[ -n "$CHMAP" ] && printf '%s\n' "$CHMAP" | sed 's/^/        канал: /'

# ---------- 3. мост ----------
line "3. Мост LMArenaBridge на $BRIDGE"
CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$BRIDGE/" 2>/dev/null || true)
case "$CODE" in
  000) warn "на порту никто не слушает — LMArenaBridge не запущен; весь чат уйдёт в Gemini" ;;
  *)   ok "порт отвечает (HTTP $CODE на /)" ;;
esac

# ---------- 4/5. живые запросы ----------
CODE=""; CHAN=""; BODY=""
chat() { # $1 = model, $2 = '' или JSON-фрагмент ",\"tools\":[...]"
    local tmp; tmp=$(mktemp)
    local hdrs
    hdrs=$(curl -s --max-time 320 -D - -o "$tmp" \
        -H 'Content-Type: application/json' \
        -d "{\"model\":\"$1\",\"messages\":[{\"role\":\"user\",\"content\":\"Проверка связи. Ответь ровно одним словом: ок\"}]$2}" \
        "$EP/v1/chat/completions" 2>/dev/null || true)
    CODE=$(printf '%s' "$hdrs" | head -n 1 | awk '{print $2}')
    CHAN=$(printf '%s' "$hdrs" | tr -d '\r' | awk 'tolower($1)=="x-engine-channel:"{print $2}')
    BODY=$(cat "$tmp" 2>/dev/null || true)
    rm -f "$tmp"
}

hint_401() { # подсказка по 401 в теле 502
    if printf '%s' "$BODY" | grep -q '401'; then
        warn "в ответе есть 401 — почти наверняка служба не видит GEMINI_API_KEY (systemd не читает ~/.bashrc; добавьте EnvironmentFile в юнит и перезапустите)"
    fi
}

line "4. Живой чат БЕЗ tools (model=arena-claude)"
chat arena-claude ''
if [ "$CODE" = "200" ]; then
    case "$CHAN" in
      "$PRIMARY") ok "ответил $PRIMARY — основной канал жив" ;;
      "")         warn "код 200, но заголовка X-Engine-Channel нет — это не engine.py или очень старая версия" ;;
      *)          warn "ответил резервный канал '$CHAN' — арена недоступна или в лимите (сам фолбэк — штатная работа)" ;;
    esac
elif [ "$CODE" = "502" ]; then
    bad "502: оба канала не ответили"
    printf '        детали: %s\n' "$(printf '%s' "$BODY" | head -c 400 | mask)"
    hint_401
else
    bad "код=${CODE:-нет} канал=${CHAN:-нет}; тело: $(printf '%s' "$BODY" | head -c 300 | mask)"
fi

line "5. Живой запрос С tools (должен ответить канал без skip_for_tools)"
chat arena-claude ',"tools":[{"type":"function","function":{"name":"ping_check","description":"проверка связи","parameters":{"type":"object","properties":{},"required":[]}}}]'
TSTATE=$(printf '%s\n' "$CHMAP" | awk -F'\t' -v c="$CHAN" '$1==c{print $2}')
if [ "$CODE" = "200" ]; then
    if [ "$TSTATE" = "skip" ]; then
        bad "tools ушли в канал '$CHAN' с skip_for_tools — конфиг движка не соответствует задумке"
    elif [ -z "$CHAN" ]; then
        warn "код 200, канал по заголовку не определён"
    elif printf '%s' "$BODY" | grep -q '"tool_calls"'; then
        ok "ответил '$CHAN', tool_calls вернулись — function calling работает"
    else
        ok "ответил '$CHAN' (текстом, без tool_calls — модель решила не звать инструмент, это допустимо)"
    fi
elif [ "$CODE" = "502" ] || [ "$CODE" = "503" ]; then
    bad "код $CODE — канал с tools не ответил"
    printf '        детали: %s\n' "$(printf '%s' "$BODY" | head -c 400 | mask)"
    hint_401
else
    bad "код=${CODE:-нет} канал=${CHAN:-нет}; тело: $(printf '%s' "$BODY" | head -c 300 | mask)"
fi

# ---------- 6. лог ----------
line "6. Хвост лога движка (последние 15 строк)"
if journalctl --user -u "$UNIT" -n 15 --no-pager 2>/dev/null | mask | sed 's/^/        /'; then
    :
fi
printf '        (пусто — движок запущен не через systemd; тогда смотрите его терминал или файл из log_file)\n'

# ---------- итог ----------
line "ИТОГ"
printf '  ok=%d  warn=%d  fail=%d\n' "$PASS" "$WARN" "$FAIL"
if [ "$FAIL" -gt 0 ]; then
    printf '  Связка НЕ рабочая: устраните FAIL-пункты (чаще всего: ключ не виден службе или мост не запущен).\n'
    exit 1
elif [ "$WARN" -gt 0 ]; then
    printf '  Базово работает, но есть замечания (WARN) — см. выше.\n'
    exit 0
else
    printf '  Всё чисто: основной канал отвечает, tools уходят куда надо, фолбэк наготове.\n'
    exit 0
fi
