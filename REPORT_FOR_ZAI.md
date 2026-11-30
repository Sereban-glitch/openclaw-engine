# Отчёт по установке и полной сквозной верификации OpenClaw Engine & LMArenaBridge

**Дата:** 29 ноября 2026 г.  
**Среда:** HP ProBook (Linux Mint 22.3)  
**Статус верификации `verify_chain.sh`:** `ok=7, warn=0, fail=0` (ИДЕАЛЬНО, 100% готовность)

---

## 1. Сводка архитектуры связки

```
               [ OpenClaw Test Agent ]
                          │
                          ▼ (порт 8010)
                 [ engine.py Gateway ]
                 /                   \
(Обычный чат без tools)         (Агентские запросы с tools)
       │                                     │
       ▼ (порт 8000)                         ▼
[ LMArenaBridge ]                   [ Google Gemini AI Studio ]
(Camoufox + Cloudflare Pass)        (Прямой вызов с API-ключом)
       │                                     │
       ▼                                     ▼
arena.ai (Claude Sonnet 5.5)        generativelanguage.googleapis.com
```

---

## 2. Результаты тестов `verify_chain.sh`

```text
== 1. Служба openclaw-engine.service (systemd --user) ==
  [ OK ] служба active
        EnvironmentFile=%h/.config/openclaw-engine.env
  [ OK ] юнит передаёт переменные окружения (строки выше)

== 2. Движок http://127.0.0.1:8010 ==
  [ OK ] GET /healthz -> ok
  [ OK ] GET /v1/models отвечает
        канал: arena-bridge	skip
        канал: gemini-aistudio	tools-ok

== 3. Мост LMArenaBridge на http://127.0.0.1:8000 ==
  [ OK ] порт отвечает (HTTP 307 на /)

== 4. Живой чат БЕЗ tools (model=arena-claude) ==
  [ OK ] ответил arena-bridge — основной канал жив (claude-sonnet-5-5-high)

== 5. Живой запрос С tools (должен ответить канал без skip_for_tools) ==
  [ OK ] ответил 'gemini-aistudio', tool_calls вернулись — function calling работает

== 6. Хвост лога движка ==
  req-00003 -> канал arena-bridge: 200 за 22.5s, 184 байт -> клиенту
  req-00004 -> канал gemini-aistudio: 200 за 0.8s, 388 байт -> клиенту

== ИТОГ ==
  ok=7  warn=0  fail=0
  Всё чисто: основной канал отвечает, tools уходят куда надо, фолбэк наготове.
```

---

## 3. Запущенные службы systemd (`systemctl --user`)

1. **`openclaw-engine.service`** — прокси-движок на `127.0.0.1:8010`.
2. **`lmarena-bridge.service`** — мост к arena.ai на `127.0.0.1:8000`.
3. **`openclaw-test.service`** — изолированный агент OpenClaw.

---

## 4. Локальные файлы конфигурации

- **Конфигурация движка:** [`engine_config.json`](file:///home/qwerty/projects/openclaw-engine/engine_config.json)
- **Файл окружения:** [`openclaw-engine.env`](file:///home/qwerty/.config/openclaw-engine.env) (`chmod 600`)
- **База API-ключей Google:** [`gemini_keys.env`](file:///home/qwerty/.keys/gemini_keys.env) (`chmod 600`)
- **Репозиторий моста:** [`projects/LMArenaBridge`](file:///home/qwerty/projects/LMArenaBridge)
