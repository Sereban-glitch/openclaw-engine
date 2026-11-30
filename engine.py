#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
engine.py — локальный OpenAI-совместимый «движок» для OpenClaw (и не только).

Что это
-------
Один файл на чистом Python (только stdlib, без зависимостей). Поднимает
HTTP-сервер на 127.0.0.1, совместимый с OpenAI Chat Completions API, и
проксирует запросы в цепочку upstream-каналов с автоматическим фолбэком:

    OpenClaw ──> engine.py (http://127.0.0.1:8010/v1)
                   |-- канал 1: мост к arena.ai (например, LMArenaBridge :8000)
                   |-- канал 2: официальный free-tier API (Gemini/Groq/OpenRouter)
                   '-- ...

Канал не ответил / таймаут / 429-5xx / длинный Retry-After — запрос молча
уходит в следующий канал. Клиент видит один стабильный эндпоинт.

Возможности
-----------
* POST /v1/chat/completions — обычный JSON и SSE-стриминг (stream: true)
* GET  /v1/models           — модели, собранные из конфига
* GET  /healthz             — статус движка и список каналов
* tool-calls проходят насквозь без искажений (критично для OpenClaw)
* флаг skip_for_tools у канала: запросы с tools идут мимо него
* ротация нескольких API-ключей канала: round-robin, мгновенный переход
  на следующий ключ при 429/401/403, «передышка» спалившихся ключей
* таймауты на канал, ретраи с учётом Retry-After, понятные логи в консоль
* заголовок X-Engine-Channel в ответе — видно, какой канал ответил
* безопасность: слушает только 127.0.0.1 (0.0.0.0 — только явным флагом),
  запись файлов только внутри рабочей папки, жёсткий запрет .env / ~/.ssh /
  файлов ключей, автоматический .bak-бэкап перед перезаписью (--init)

Быстрый старт (Linux Mint / Ubuntu / Termux)
--------------------------------------------
    python3 engine.py --init     # создаст пример конфига engine_config.json
    nano engine_config.json      # вписать свои каналы и ключи
    python3 engine.py            # запустить на 127.0.0.1:8010

Опции:  --port --host --config --workdir --init --version
Переменные окружения: ENGINE_PORT, ENGINE_HOST, ENGINE_CONFIG,
ключи каналов — через api_key_env (например GEMINI_API_KEY).

Подключение к OpenClaw (раздел models.providers в конфиге)
----------------------------------------------------------
    {
      "models": {
        "providers": {
          "engine": {
            "baseUrl": "http://127.0.0.1:8010/v1",
            "apiKey": "engine-local",
            "api": "openai-completions",
            "models": [
              {"id": "arena-claude", "contextWindow": 200000},
              {"id": "free-gemini-flash", "contextWindow": 1000000}
            ]
          }
        }
      },
      "agents": {"defaults": {"model": {"primary": "engine/arena-claude"}}}
    }

Точная схема зависит от версии OpenClaw — см. страницу «Custom providers»
в официальной документации (docs.openclaw.ai). В старых версиях был баг:
кастомный провайдер принимался, но запросы тихо падали в фолбэк Anthropic
(GitHub issue #3307, закрыт в марте 2026) — держи OpenClaw свежим.

Каналы (engine_config.json)
---------------------------
    name            — имя для логов и заголовка X-Engine-Channel
    base_url        — корень API канала; движок добавит /chat/completions
                      (если base_url уже кончается на /chat/completions —
                      используется как есть)
    api_key         — ключ(и) прямо в конфиге (не рекомендуется):
                      строка или список строк
    api_key_env     — имя переменной окружения с ключом, список имён
                      (напр. ["GEMINI_API_KEY","GEMINI_API_KEY_2"]) или
                      одна переменная с несколькими ключами через запятую
    timeout         — таймаут запроса в секундах (по умолчанию 120)
    retries         — доп. попытки внутри канала при 429/5xx (по умолчанию 1)
    models          — какие модели объявляет канал (маршрутизация запросов)
    model_map       — подмена id модели; "*" — модель по умолчанию
    skip_for_tools  — true: запросы с tools идут мимо этого канала
    extra_headers   — дополнительные заголовки upstream (напр. для OpenRouter)
    enabled         — false: канал выключен

Маршрутизация: запрос идёт сначала в каналы, объявившие эту модель (по
порядку конфига), затем в остальные как в резерв. Запрос с tools идёт
только в каналы без skip_for_tools; если таких нет — 503 с внятной ошибкой.

Ротация ключей: ключи канала собираются со всех источников (api_key +
api_key_env). Запросы распределяются по ним по кругу; при 429/401/403
движок мгновенно берёт следующий ключ, а поймавший лимит отдыхает
(45 c после RPM-лимита, до 15 мин по длинному Retry-After, 5 мин после
401/403). Число ключей канала видно в /healthz (сами ключи не светятся).

Про мост к arena.ai
-------------------
Рекомендуемая связка — проект CloudWaddie/LMArenaBridge: OpenAI-совместимый
мост к arena.ai (порт 8000, POST /api/v1/chat/completions, управление
ключами в /dashboard, Python 3.12+, Playwright). Важно знать ограничения:

  * tool calling НЕ поддерживается — OpenClaw через него «говорит, но не
    делает». Лечение: skip_for_tools: true у arena-канала + рабочий
    резервный канал с tool calling;
  * arena.ai жёстко лимитирует создание чатов (Retry-After около 20 минут)
    — при таком ответе движок не ждёт, а сразу уходит в резервный канал;
  * мост живёт на cookie браузерной сессии и ломается при изменениях API;
  * это неофициальный доступ к потребительской платформе: те же риски
    бана аккаунта, что были с Google Antigravity. Ты предупреждён.

Требования: Python 3.8+ (проверено на 3.10-3.12), только стандартная
библиотека. Работает на Linux, macOS, Windows и в Termux (Android).
Лицензия: MIT. Версия: 1.1.0
"""

import argparse
import copy
import json
import os
import queue
import re
import shutil
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.1.0"

# ---------------------------------------------------------------------------
# Конфигурация
# ---------------------------------------------------------------------------

DEFAULT_CONFIG = {
    "host": "127.0.0.1",
    "port": 8010,
    "request_timeout_default": 120,
    "retries_default": 1,
    "fallback_on_status": [429, 500, 502, 503, 504],
    "max_wait_retry_after": 5,
    "max_body_bytes": 20 * 1024 * 1024,
    "api_key": "",
    "log_file": "",
    "advertised_models": [],
    "channels": [],
}

EXAMPLE_CONFIG = {
    "host": "127.0.0.1",
    "port": 8010,
    "request_timeout_default": 120,
    "retries_default": 1,
    "fallback_on_status": [429, 500, 502, 503, 504],
    "max_wait_retry_after": 5,
    "max_body_bytes": 20971520,
    "api_key": "",
    "log_file": "",
    "advertised_models": [],
    "channels": [
        {
            "name": "arena-bridge",
            "enabled": True,
            "base_url": "http://127.0.0.1:8000/api/v1",
            "api_key": "",
            "api_key_env": "ARENA_BRIDGE_API_KEY",
            "timeout": 300,
            "retries": 0,
            "skip_for_tools": True,
            "models": ["arena-claude", "arena-opus"],
            "model_map": {
                "arena-claude": "claude-sonnet-5-5-high",
                "arena-opus": "claude-opus-4.5",
                "*": "claude-sonnet-5-5-high"
            },
            "extra_headers": {}
        },
        {
            "name": "gemini-aistudio",
            "enabled": True,
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "api_key": "",
            "api_key_env": ["GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"],
            "timeout": 120,
            "retries": 1,
            "skip_for_tools": False,
            "models": ["gemini-3.8-flash"],
            "model_map": {"*": "gemini-3.8-flash"},
            "extra_headers": {}
        }
    ]
}

STATE = {
    "workdir": None,
    "log_lock": threading.Lock(),
    "log_fh": None,
    "start_time": time.time(),
    "req_counter": 0,
    "req_lock": threading.Lock(),
    # ротация ключей каналов:
    "keys_lock": threading.Lock(),
    "key_rr": {},         # имя канала -> счётчик round-robin
    "key_cooldown": {},   # (канал, ключ) -> unix-ts, до которого ключ отдыхает
}

# Без прокси из окружения: upstream-каналы почти всегда локальные или прямые.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# ---------------------------------------------------------------------------
# Безопасность файлового контура (по ТЗ)
# ---------------------------------------------------------------------------

BLOCKED_BASENAMES = {".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
                     "authorized_keys", "known_hosts"}
BLOCKED_SUFFIXES = (".pem", ".key")


class EngineSecurityError(Exception):
    """Попытка движения по запрещённому пути."""


def guard_path(path, for_write=False):
    """Проверка пути: без .env / ключей / ~/.ssh; запись — только в workdir."""
    p = os.path.abspath(os.path.expanduser(str(path)))
    home_ssh = os.path.abspath(os.path.join(os.path.expanduser("~"), ".ssh"))
    for part in p.split(os.sep):
        if part in BLOCKED_BASENAMES or part == ".ssh":
            raise EngineSecurityError("доступ к секретам запрещён: %s" % p)
    base = os.path.basename(p).lower()
    if base.endswith(BLOCKED_SUFFIXES):
        raise EngineSecurityError("файлы ключей запрещены: %s" % p)
    if for_write:
        wd = os.path.abspath(STATE["workdir"])
        if p != wd and not p.startswith(wd + os.sep):
            raise EngineSecurityError(
                "запись вне рабочей папки запрещена: %s (workdir=%s)" % (p, wd))
    return p


def backup_file(path):
    """Бэкап перед изменением файла (по ТЗ). Возвращает имя копии или None."""
    if os.path.exists(path):
        bak = "%s.bak.%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(path, bak)
        return bak
    return None

# ---------------------------------------------------------------------------
# Логирование
# ---------------------------------------------------------------------------


def log(level, msg):
    line = "[%s] [%-5s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), level, msg)
    with STATE["log_lock"]:
        print(line, file=sys.stderr, flush=True)
        fh = STATE.get("log_fh")
        if fh:
            try:
                fh.write(line + "\n")
                fh.flush()
            except Exception:
                pass


def next_req_id():
    with STATE["req_lock"]:
        STATE["req_counter"] += 1
        n = STATE["req_counter"]
    return "req-%05d" % n

# ---------------------------------------------------------------------------
# Конфиг: загрузка и хелперы каналов
# ---------------------------------------------------------------------------


def deep_merge(base, override):
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def load_config(path):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path and os.path.exists(path):
        p = guard_path(path, for_write=False)
        with open(p, "r", encoding="utf-8") as f:
            user = json.load(f)
        if not isinstance(user, dict):
            raise SystemExit("Конфиг должен быть JSON-объектом: %s" % path)
        deep_merge(cfg, user)
        log("INFO", "конфиг загружен: %s (каналов: %d)"
            % (path, len(cfg.get("channels") or [])))
    else:
        log("INFO", "конфиг %s не найден — встроенные значения (--init создаст пример)" % path)
    if os.environ.get("ENGINE_PORT"):
        cfg["port"] = int(os.environ["ENGINE_PORT"])
    if os.environ.get("ENGINE_HOST"):
        cfg["host"] = os.environ["ENGINE_HOST"]
    return cfg


def valid_channel(ch):
    return isinstance(ch, dict) and bool(ch.get("name")) and bool(ch.get("base_url"))


def channel_keys(ch):
    """Все ключи канала (для ротации). Источники: api_key (строка или
    список) и api_key_env (одно имя или список имён). Значение каждой
    переменной может содержать несколько ключей через запятую/пробел.
    Дубликаты убираются, порядок первого появления сохраняется."""
    keys = []

    def _add(val):
        for k in re.split(r"[,\s]+", str(val or "")):
            k = k.strip()
            if k and k not in keys:
                keys.append(k)

    ak = ch.get("api_key")
    if isinstance(ak, (list, tuple)):
        for v in ak:
            _add(v)
    else:
        _add(ak)
    env = ch.get("api_key_env")
    envs = list(env) if isinstance(env, (list, tuple)) else ([env] if env else [])
    for name in envs:
        _add(os.environ.get(str(name), ""))
    return keys


# Статусы, при которых пробуем СЛЕДУЮЩИЙ ключ канала (ротация):
ROTATE_STATUSES = (401, 403, 429)
KEY_COOLDOWN_RPM = 45.0     # сек: передышка после 429 без Retry-After (окно RPM)
KEY_COOLDOWN_MAX = 900.0    # сек: потолок передышки при длинном Retry-After
KEY_COOLDOWN_AUTH = 300.0   # сек: передышка после 401/403 (ключ подозрителен)


def channel_timeout(ch, cfg):
    try:
        return float(ch.get("timeout") or cfg["request_timeout_default"])
    except (TypeError, ValueError):
        return float(cfg["request_timeout_default"])


def channel_retries(ch, cfg):
    try:
        return max(0, int(ch.get("retries", cfg["retries_default"])))
    except (TypeError, ValueError):
        return int(cfg["retries_default"])


def pick_channels(cfg, model, has_tools):
    """Каналы для запроса: сначала объявившие модель, потом остальные."""
    all_ch = cfg.get("channels") or []
    chans = [c for c in all_ch if valid_channel(c) and c.get("enabled", True)]
    bad = [str(c.get("name", "?")) for c in all_ch
           if not (valid_channel(c) and c.get("enabled", True))]
    if bad:
        log("WARN", "пропущены выключенные/некорректные каналы: %s" % ", ".join(bad))
    matching = [c for c in chans if model in (c.get("models") or [])]
    rest = [c for c in chans if c not in matching]
    pool = matching + rest
    if has_tools:
        pool = [c for c in pool if not c.get("skip_for_tools")]
    return pool


def advertised_models(cfg):
    ids = []
    for c in (cfg.get("channels") or []):
        if valid_channel(c) and c.get("enabled", True):
            for m in (c.get("models") or []):
                if m not in ids:
                    ids.append(m)
    for m in (cfg.get("advertised_models") or []):
        if m not in ids:
            ids.append(m)
    return ids or ["default"]


def parse_retry_after(val):
    if not val:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return 9999.0  # HTTP-date и мусор считаем «очень долго» -> фолбэк

# ---------------------------------------------------------------------------
# HTTP-сервер
# ---------------------------------------------------------------------------


class EngineHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "EngineGateway/" + VERSION
    cfg = None  # прокидывается при старте

    def log_message(self, fmt, *args):
        pass  # свои логи пишем сами

    # --- ответы ---

    def _send_raw(self, status, data, content_type="application/json; charset=utf-8",
                  headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, status, obj, headers=None):
        self._send_raw(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       headers=headers)

    def _error(self, status, etype, message):
        return self._send_json(status, {"error": {"message": message,
                                                  "type": etype, "code": etype}})

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > self.cfg["max_body_bytes"]:
            self.close_connection = True
            self._error(413, "payload_too_large",
                        "тело запроса больше %d байт" % self.cfg["max_body_bytes"])
            return None
        return self.rfile.read(length) if length > 0 else b""

    def _auth_ok(self):
        want = str(self.cfg.get("api_key") or "")
        if not want:
            return True
        got = self.headers.get("Authorization") or ""
        return got == "Bearer " + want

    # --- маршруты ---

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path == "/healthz":
            chans = []
            for c in (self.cfg.get("channels") or []):
                if valid_channel(c) and c.get("enabled", True):
                    chans.append({"name": c.get("name"),
                                  "base_url": c.get("base_url"),
                                  "skip_for_tools": bool(c.get("skip_for_tools")),
                                  "keys": len(channel_keys(c))})
            self._send_json(200, {"status": "ok", "version": VERSION,
                                  "uptime_s": round(time.time() - STATE["start_time"], 1),
                                  "workdir": os.path.abspath(STATE["workdir"]),
                                  "channels": chans})
        elif path == "/v1/models":
            data = [{"id": m, "object": "model", "created": 0, "owned_by": "engine"}
                    for m in advertised_models(self.cfg)]
            self._send_json(200, {"object": "list", "data": data})
        elif path == "/":
            self._send_json(200, {"service": "engine.py", "version": VERSION,
                                  "endpoints": ["/v1/models", "/v1/chat/completions",
                                                "/healthz"]})
        else:
            self._error(404, "not_found", "нет маршрута: %s" % path)

    def do_POST(self):
        path = self.path.split("?")[0].rstrip("/")
        body = self._read_body()  # вычитываем всегда, чтобы не ломать keep-alive
        if body is None:
            return
        if path not in ("/v1/chat/completions", "/chat/completions"):
            self._error(404, "not_found", "нет маршрута: %s" % path)
            return
        if not self._auth_ok():
            self._error(401, "invalid_api_key",
                        "движок ожидает Authorization: Bearer <api_key из конфига>")
            return
        self._handle_chat(body)

    # --- основной обработчик ---

    def _handle_chat(self, raw):
        rid = next_req_id()
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception as e:
            log("WARN", "%s битый JSON от клиента (%d байт): %r"
                % (rid, len(raw), raw[:200]))
            self._error(400, "invalid_json", "не удалось разобрать JSON: %s" % e)
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
            self._error(400, "invalid_request", "ожидаю JSON с полем messages[]")
            return
        model = str(payload.get("model") or "default")
        stream = bool(payload.get("stream"))
        has_tools = bool(payload.get("tools"))
        log("INFO", "%s <- chat/completions model=%s stream=%s tools=%s msgs=%d"
            % (rid, model, stream, has_tools, len(payload["messages"])))

        pool = pick_channels(self.cfg, model, has_tools)
        if not pool:
            if has_tools:
                self._error(503, "no_channel_for_tools",
                            "все каналы помечены skip_for_tools, а в запросе есть tools")
            else:
                self._error(503, "no_channel", "нет ни одного включённого канала")
            return

        fails = []
        for i, ch in enumerate(pool):
            ok, err = self._try_channel(rid, ch, payload, model, stream, i + 1, len(pool))
            if ok:
                return
            fails.append(err)
        self._error(502, "all_channels_failed",
                    "ни один канал не ответил: " + " | ".join(fails))

    def _pickup_keys(self, ch):
        """Ключи канала в порядке подачи: round-robin старта + пропуск
        отдыхающих после 429/401/403. Если отдыхают все — отдаём все
        (лучше попробовать, чем отказаться)."""
        name = str(ch.get("name"))
        keys = channel_keys(ch)
        if len(keys) < 2:
            return keys
        with STATE["keys_lock"]:
            idx = STATE["key_rr"].get(name, 0)
            STATE["key_rr"][name] = idx + 1
        i = idx % len(keys)
        ordered = keys[i:] + keys[:i]
        now = time.time()
        fresh = [k for k in ordered
                 if STATE["key_cooldown"].get((name, k), 0) <= now]
        return fresh if fresh else ordered

    def _rest_key(self, name, key, retry_after, code):
        """Отправляет ключ на передышку после 429/401/403."""
        now = time.time()
        if code == 429:
            if retry_after is not None and retry_after > self.cfg["max_wait_retry_after"]:
                until = now + min(retry_after, KEY_COOLDOWN_MAX)
            else:
                until = now + KEY_COOLDOWN_RPM
        else:
            until = now + KEY_COOLDOWN_AUTH
        with STATE["keys_lock"]:
            STATE["key_cooldown"][(name, key)] = until
        log("INFO", "ключ канала %s (HTTP %d) отдыхает до %s"
            % (name, code, time.strftime("%H:%M:%S", time.localtime(until))))

    def _try_channel(self, rid, ch, payload, model, stream, pos, total):
        name = str(ch.get("name"))
        out = dict(payload)
        mmap = ch.get("model_map") or {}
        out["model"] = mmap.get(model, mmap.get("*", model))
        keys = self._pickup_keys(ch)
        base = str(ch["base_url"]).rstrip("/")
        url = base if base.endswith("/chat/completions") else base + "/chat/completions"

        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        timeout = channel_timeout(ch, self.cfg)
        retries = channel_retries(ch, self.cfg)
        log("INFO", "%s -> канал %s (%d/%d) model=%s timeout=%.0fs%s"
            % (rid, name, pos, total, out["model"], timeout,
               (" (ключей: %d)" % len(keys)) if keys else ""))

        ki = 0
        attempt = 0
        while True:
            attempt += 1
            key = keys[ki] if keys else ""
            ktag = (" ключ %d/%d" % (ki + 1, len(keys))) if keys else ""
            headers = {"Content-Type": "application/json", "Accept": "application/json",
                       "User-Agent": "engine.py/" + VERSION}
            if key:
                headers["Authorization"] = "Bearer " + key
            for hk, hv in (ch.get("extra_headers") or {}).items():
                headers[str(hk)] = str(hv)

            t0 = time.time()
            try:
                resp = OPENER.open(
                    urllib.request.Request(url, data=data, headers=headers, method="POST"),
                    timeout=timeout)
            except urllib.error.HTTPError as e:
                dt = time.time() - t0
                snippet = ""
                try:
                    snippet = e.read(2048).decode("utf-8", "replace")
                except Exception:
                    pass
                ra = parse_retry_after(e.headers.get("Retry-After") if e.headers else None)
                log("WARN", "%s канал %s%s: HTTP %d за %.1fs%s%s"
                    % (rid, name, ktag, e.code, dt,
                       (" " + snippet[:200]) if snippet else "",
                       (" Retry-After=%s" % ra) if ra is not None else ""))
                if keys and e.code in ROTATE_STATUSES:
                    # 429/401/403: ключу передышка, запросу — следующий ключ
                    self._rest_key(name, keys[ki], ra, e.code)
                    if ki + 1 < len(keys):
                        ki += 1
                        log("INFO", "%s канал %s: перехожу на ключ %d/%d"
                            % (rid, name, ki + 1, len(keys)))
                        continue
                can_retry = (e.code in (self.cfg.get("fallback_on_status") or [])
                             and attempt <= retries
                             and (ra is None or ra <= self.cfg["max_wait_retry_after"]))
                if can_retry:
                    wait = 1.0 if ra is None else min(ra, self.cfg["max_wait_retry_after"])
                    log("INFO", "%s повтор канала %s через %.1fs" % (rid, name, wait))
                    time.sleep(wait)
                    continue
                return False, "%s: HTTP %d" % (name, e.code)
            except urllib.error.URLError as e:
                dt = time.time() - t0
                reason = getattr(e, "reason", e)
                if isinstance(reason, (socket.timeout, TimeoutError)):
                    what = "таймаут %.0fs" % timeout
                else:
                    what = "нет соединения (%s)" % reason
                log("WARN", "%s канал %s: %s за %.1fs" % (rid, name, what, dt))
                if attempt <= retries:
                    time.sleep(1.0)
                    continue
                return False, "%s: %s" % (name, what)
            except Exception as e:
                log("WARN", "%s канал %s: неожиданная ошибка: %r" % (rid, name, e))
                return False, "%s: %r" % (name, e)

            # --- 2xx: успех ---
            if stream:
                return self._relay_stream(rid, resp, name, ktag)
            try:
                body = resp.read()
            except Exception as e:
                log("WARN", "%s канал %s: обрыв при чтении ответа: %r" % (rid, name, e))
                return False, "%s: обрыв ответа" % name
            try:
                json.loads(body.decode("utf-8"))
            except Exception:
                log("WARN", "%s канал %s: ответ не JSON — следующий канал" % (rid, name))
                return False, "%s: битый JSON" % name
            dt = time.time() - t0
            log("INFO", "%s канал %s%s: 200 за %.1fs, %d байт -> клиенту"
                % (rid, name, ktag, dt, len(body)))
            self._send_raw(200, body, "application/json",
                           headers={"X-Engine-Channel": name})
            return True, None

    def _relay_stream(self, rid, resp, name, ktag=""):
        """Ретрансляция SSE. До первого байта фолбэк ещё возможен."""
        q = queue.Queue()

        def reader():
            try:
                for line in resp:
                    q.put(line)
            except Exception as e:
                q.put(e)
            finally:
                q.put(None)

        threading.Thread(target=reader, daemon=True).start()
        try:
            first = q.get(timeout=30.0)
        except queue.Empty:
            first = None
        if first is None or isinstance(first, Exception):
            why = "нет данных за 30с" if first is None else repr(first)
            log("WARN", "%s канал %s%s: стрим не начался (%s) — следующий канал"
                % (rid, name, ktag, why))
            try:
                resp.close()
            except Exception:
                pass
            return False, "%s: стрим не начался" % name

        committed = False
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("X-Engine-Channel", name)
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            committed = True

            def w(b):
                self.wfile.write(b)
                self.wfile.flush()

            w(first)
            saw_done = first.strip() == b"data: [DONE]"
            while True:
                try:
                    item = q.get(timeout=15.0)
                except queue.Empty:
                    w(b": ping\n\n")  # держим соединение на длинных раздумьях upstream
                    continue
                if item is None:
                    break
                if isinstance(item, Exception):
                    log("WARN", "%s канал %s: обрыв стрима: %r" % (rid, name, item))
                    w(b'data: {"error": {"message": "upstream stream aborted", '
                      b'"type": "engine_stream_error"}}\n\n')
                    break
                if item.strip() == b"data: [DONE]":
                    saw_done = True
                w(item)
            if not saw_done:
                w(b"data: [DONE]\n\n")
            log("INFO", "%s канал %s%s: стрим завершён" % (rid, name, ktag))
            return True, None
        except (BrokenPipeError, ConnectionResetError):
            log("WARN", "%s клиент отключился во время стрима" % rid)
            return committed, None if committed else "%s: стрим не начался" % name
        except Exception as e:
            log("ERROR", "%s сбой отдачи стрима: %r" % (rid, e))
            if not committed:
                return False, "%s: сбой стрима" % name
            return True, None

# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="engine.py",
        description="Локальный OpenAI-совместимый движок-шлюз с цепочкой каналов. "
                    "Подробная инструкция — в начале этого файла.")
    ap.add_argument("--host", default=None,
                    help="адрес (по умолчанию 127.0.0.1; 0.0.0.0 — только осознанно)")
    ap.add_argument("--port", type=int, default=None,
                    help="порт (по умолчанию 8010; env ENGINE_PORT)")
    ap.add_argument("--config", default="engine_config.json",
                    help="путь к конфигу (env ENGINE_CONFIG)")
    ap.add_argument("--workdir", default=None,
                    help="рабочая папка (по умолчанию — текущая)")
    ap.add_argument("--init", action="store_true",
                    help="создать пример конфига и выйти")
    ap.add_argument("--version", action="store_true", help="показать версию")
    args = ap.parse_args(argv)

    if args.version:
        print("engine.py %s" % VERSION)
        return 0

    STATE["workdir"] = os.path.abspath(args.workdir or os.getcwd())
    cfg_path = os.environ.get("ENGINE_CONFIG") or args.config
    if not os.path.isabs(cfg_path) and args.workdir:
        cfg_path = os.path.join(STATE["workdir"], cfg_path)

    if args.init:
        target = os.path.abspath(cfg_path)
        try:
            p = guard_path(target, for_write=True)
        except EngineSecurityError as e:
            print("ОТКАЗ: %s" % e, file=sys.stderr)
            return 2
        bak = backup_file(p)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(EXAMPLE_CONFIG, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("Создан пример конфига: %s" % p)
        if bak:
            print("Прежний конфиг сохранён: %s" % bak)
        print("Дальше: отредактируй каналы и запусти  python3 engine.py --config %s" % p)
        return 0

    cfg = load_config(cfg_path)
    if args.host:
        cfg["host"] = args.host
    if args.port:
        cfg["port"] = args.port

    lf = str(cfg.get("log_file") or "")
    if lf:
        try:
            lp = guard_path(lf, for_write=True)
            STATE["log_fh"] = open(lp, "a", encoding="utf-8")
            log("INFO", "лог-файл: %s" % lp)
        except EngineSecurityError as e:
            log("WARN", "лог-файл отклонён защитой: %s" % e)

    if cfg["host"] not in ("127.0.0.1", "localhost", "::1"):
        log("WARN", "ВНИМАНИЕ: сервер слушает %s — он будет виден с других машин!" % cfg["host"])
    if not any(valid_channel(c) and c.get("enabled", True) for c in (cfg.get("channels") or [])):
        log("WARN", "в конфиге нет ни одного канала — запросы будут 503/502")

    EngineHandler.cfg = cfg
    try:
        srv = ThreadingHTTPServer((cfg["host"], int(cfg["port"])), EngineHandler)
    except OSError as e:
        log("ERROR", "не удалось занять %s:%s: %s" % (cfg["host"], cfg["port"], e))
        return 1
    srv.daemon_threads = True

    chain = " -> ".join(str(c.get("name")) for c in (cfg.get("channels") or [])
                        if valid_channel(c) and c.get("enabled", True)) or "нет"
    log("INFO", "engine.py %s запущен: http://%s:%d/v1 (workdir=%s, pid=%d)"
        % (VERSION, cfg["host"], cfg["port"], STATE["workdir"], os.getpid()))
    log("INFO", "цепочка каналов: %s" % chain)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("INFO", "получен Ctrl+C, останавливаюсь")
    finally:
        srv.server_close()
        log("INFO", "остановлен")
    return 0


if __name__ == "__main__":
    sys.exit(main())
