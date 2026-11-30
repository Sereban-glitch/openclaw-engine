# Запрос (Prompt) для разработчика Z.ai (GLM-5.3)

Привет! Движок `engine.py` v1.1.0 с авторотацией 6 ключей Gemini и мост `LMArenaBridge` успешно развёрнуты на ноутбуке владельца под systemd. Сквозная проверка `verify_chain.sh` показала идеальный результат: `ok=7, warn=0, fail=0`.

Теперь мы переходим к практическим сценариям и экспериментам с агентом **OpenClaw**. 
Нам нужен аналитический документ / отчёт (в формате структурированного Markdown или подготовленного к печати в PDF) с **топовыми прикладными сценариями для OpenClaw на 2026 год**, проверенными разведкой по открытым источникам (OSINT, GitHub, AI community best practices 2026).

---

### 1. Наш стек и аппаратное окружение (Hardware & OS)
- **Основной рабочий цех (ноутбук владельца):**
  - Модель: HP ProBook 440 G3
  - ОС: Linux Mint 22.3 (64-bit, ядро Linux 6.8)
  - CPU: Intel Core i5-6200U (2 ядра / 4 потока)
  - ОЗУ: 15 GiB RAM + 9.3 GiB ZRAM, быстрый SSD 240 ГБ
  - Локальный стек: Python 3.12, Node.js 24, Git, systemd user services, headless Chromium / Camoufox, bash-автоматизация.
- **Мобильный пульт управления:**
  - Black Shark 2 (Termux / PRoot, ARM64, запуск легковесных Go-утилит и GopherGPT).
- **Продакшн-сервер (Cloud VM):**
  - GCP Compute Engine `agrobot-prod` (IP `35.209.212.217`), 1 ГБ ОЗУ, PostgreSQL 15, Caddy, systemd-демоны.

---

### 2. Текущая конфигурация OpenClaw и движка
- **Тестовый изолированный агент:**
  - Развёрнут в `/home/qwerty/projects/openclaw-test-agent/` (сервис `openclaw-test.service`).
  - Провайдер `engine` смотрит на `http://127.0.0.1:8010/v1` (OpenAI-compatible).
- **Связка прокси-движка `engine.py` (порт 8010):**
  - **Канал 1 (`arena-bridge` на порту 8000):** локальный `LMArenaBridge` (Camoufox headless, сессия `arena-auth-prod-v1`), модель `claude-sonnet-5-5-high` для разговорных задач. Флаг `skip_for_tools: true`.
  - **Канал 2 (`gemini-aistudio`):** пул из 6 бесплатных API-ключей Google AI Studio с круговой авторотацией (cooldown, отслеживание 429), модель `gemini-2.5-flash` для вызова инструментов (tool calls / function calling).
  - Задержка вызова инструментов: ~0.8–0.9 сек. Суммарный лимит: ~60 запросов/мин.

---

### 3. Активные проекты владельца и репозитории GitHub
- **Профиль на GitHub:** `https://github.com/Sereban-glitch`
- **Ключевые направления и репозитории:**
  1. **Юридический AI-ассистент:** [`info-bot-go`](https://github.com/Sereban-glitch/info-bot-go) (Smart Zapyt — генерация запросов «Доступ до правди», SMTP/IMAP, интеграция с госорганами).
  2. **Строительный AI-ассистент:** [`proakt-build-bot`](https://github.com/Sereban-glitch/proakt-build-bot) / [`proakt360-web`](https://github.com/Sereban-glitch/proakt360-web) (составление актов выполненных работ, парсинг голоса, экспорт в Excel).
  3. **Автоматический видеомонтаж и медиа:** [`tubecook`](https://github.com/Sereban-glitch/tubecook) / [`svobodnye-lyudi-shorts-pipeline`](https://github.com/Sereban-glitch/svobodnye-lyudi-shorts-pipeline) (YouTube Shorts, Edge-TTS, караоке-субтитры ASS, VAAPI, Playwright).
  4. **Мониторинг сайтов и OSINT:** [`bot_skaner_saitov`](https://github.com/Sereban-glitch/bot_skaner_saitov) (мониторинг обновлений, парсинг, сводки в Telegram).
  5. **Легковесные LLM и инфраструктура:** [`gophergpt`](https://github.com/Sereban-glitch/gophergpt) (Go-трансформер с нуля), [`shark-dashboard`](https://github.com/Sereban-glitch/shark-dashboard) (Go + HTMX + SSE мониторинг).

---

### 4. Что требуется от разработчика (ТЗ на исследование)
Подготовь комплексный отчёт / PDF со сценариями для **OpenClaw**, учитывая наши железные рамки (CPU без дискретной GPU, 15 ГБ ОЗУ, лимиты API Gemini и бесплатный Claude через Arena):

1. **Топ-5 прикладных сценариев для OpenClaw в связке с нашими проектами:**
   - Автономный ревьювер и баг-фиксер для Go / Node.js репозиториев (`info-bot-go`, `proakt-build-bot`).
   - Автоматизация сборки и рендеринга Shorts / новостных сводок в `tubecook` (управление пайплайном через агента).
   - Мониторинг и OSINT-разведка (парсинг сайтов, анализ документов через `bot_skaner_saitov`).
   - Персональный локальный ассистент с доступом к браузеру через CDP и файловой системе ноутбука.
   - Сценарий с мультиагентным взаимодействием (OpenClaw + локальные микросервисы).
2. **Архитектура запуска сценариев через текущий `engine.py`:**
   - Какие системные промпты и скиллы (skills) нужно прописать агенту OpenClaw для каждого сценария.
   - Как распределять нагрузку, чтобы не выбивать лимиты.
3. **Готовые команды и тестовые кейсы:**
   - Пошаговые сценарии для проверки (что запустить, какой результат ожидается).
4. **Оформление:**
   - Структурированный отчёт на русском языке, готовый к чтению с мобильного экрана или экспорту в PDF.
