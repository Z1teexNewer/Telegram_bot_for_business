# Архитектура: Telegram-бот для бизнеса («Заявки + Каталог + Google Sheets + Оплата»)

Стек: **Python · aiogram 3 · SQLite (WAL) · gspread · FastAPI · paytechuz (sandbox)**

---

## 1. Структура проекта

```text
4_telegram_bot_for_business/
├── .env                    # секреты (вне git)
├── .env.example            # шаблон переменных окружения
├── .gitignore              # исключает .env, secrets/, *.db*, __pycache__/
├── requirements.txt        # зависимости проекта
├── ARCHITECTURE.md         # этот документ
├── secrets/                # JSON-ключ сервисного аккаунта Google (вне git)
├── main.py                 # точка входа: сборка Bot/Dispatcher, lifespan FastAPI, фоновые задачи
├── config.py               # pydantic-settings: загрузка и валидация .env (fail-fast)
├── handlers/               # роутеры по фичам: start, catalog, lead_fsm, payment, admin
├── keyboards/              # inline/reply клавиатуры и классы CallbackData
├── states/                 # состояния FSM (MemoryStorage)
├── filters/                # проверки доступа (IsAdmin на весь admin-роутер)
├── middlewares/            # язык (RU/UZ), сессия БД, rate limiting, мета-логирование
├── services/               # бизнес-логика: заявки, оплата, синхронизация Sheets, рассылка
├── integrations/           # клиенты внешних API: sheets.py (gspread), paytech.py
├── db/                     # SQLite (WAL), схема/миграции, репозитории
└── locales/                # тексты на RU и UZ (RU по умолчанию)
```

---

## 2. Принятые архитектурные и security-решения

### Оплата и вебхуки (`FastAPI` + `paytechuz`)
- Встроенный **FastAPI**-сервер запускается рядом с ботом (в одном процессе / event loop).
- Цена и валюта при создании платежа берутся **только из таблицы `products` в SQLite**, никогда из `CallbackData` или текста пользователя.
- Коллбек/вебхук проверяет подпись/секрет платёжного шлюза до любых изменений в БД.
- Идемпотентность обеспечивается на уровне БД:
  - `UNIQUE` на `order_id` и `provider_payment_id` (в SQLite допустимо несколько `NULL`, пока ID не присвоен шлюзом).
  - Атомарная смена статуса:
    ```sql
    UPDATE payments
    SET status = 'paid',
        provider_payment_id = ?,
        paid_at = CURRENT_TIMESTAMP,
        updated_at = CURRENT_TIMESTAMP
    WHERE order_id = ? AND status = 'pending';
    ```
    Уведомление пользователю/админу и пометка заказа выполняются **только если `cursor.rowcount == 1`**.

### Google Sheets (`gspread`) и защита от Formula Injection
- **Источник правды:**
  - Заявки (`leads`): **SQLite**. При сбое Sheets API заявка не теряется — остаётся в БД с флагом `sheets_sync_status = 'pending' | 'failed'` и возможностью retry из фоновой очереди.
  - Каталог (`products`): **Google Sheets**. В SQLite хранится локальный кэш товаров, который обновляется фоновой синхронизацией (и по кнопке/команде админа). Бот всегда читает каталог из SQLite — не блокируется и не падает при лимитах Google.
- **Вызов `gspread`:** через фоновую очередь + `asyncio.to_thread(...)`, чтобы не блокировать event loop aiogram.
- **Защита от Formula Injection — выбран `value_input_option="RAW"`:**
  - **Почему оптимальнее экранирования ведущих `= + - @`:**
    1. Номера телефонов в Узбекистане начинаются с `+` (`+998901234567`). При `USER_ENTERED` таблица либо пытается распарсить их как формулу/число, либо требует костыля с апострофом `'`. При `RAW` строка записывается буквально и не искажается.
    2. Защита работает на уровне API Google Sheets — её невозможно обойти пробелами, переносами строк или спецсимволами, в отличие от ручной проверки первого символа.
    3. Для строк-заявок формулы не нужны — это чистые данные.
- **Секреты:** файл сервисного аккаунта хранится в `secrets/` (в `.gitignore`), права доступа — только к одной конкретной таблице.

### SQLite (WAL) и FSM
- FSM: **`MemoryStorage`** (на текущем этапе без усложнения внешними хранилищами).
- При каждом подключении к БД выполняются PRAGMA:
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA busy_timeout = 5000;
  PRAGMA foreign_keys = ON;
  ```
- Единый формат флага блокировки пользователя: **`is_blocked`** (`0` — активен, `1` — заблокировал бота). В выборках для рассылки используем `WHERE is_blocked = 0 AND user_id > ? ORDER BY user_id ASC`.

### Доступ, анти-спам, логирование и разметка
- **`IsAdmin`:** навешивается на **весь `admin`-роутер** целиком, список ID читается из `.env` (`ADMIN_IDS`).
- **Rate limiting:** лёгкий middleware (sliding window / token bucket в памяти по `user_id`), особенно строгий для создания заявок и генерации платёжных ссылок.
- **Логирование:** middleware пишет только метаданные события (`user_id`, timestamp, тип события, команда/`callback` action) и факт/тип ошибки. **Запрещено логировать** ПДн (ФИО, телефон, текст заявки), токены, `.env` и тела запросов с секретами.
- **Разметка сообщений:** там, где выводится пользовательский ввод (имя, телефон, комментарий, текст заявки), отправляем **без `parse_mode`** (`parse_mode=None`), чтобы ввод не мог сломать `HTML`/`MarkdownV2`.

### Рассылки (`broadcast_tasks`)
- Пауза между сообщениями: `await asyncio.sleep(0.05)` (~20 сообщений/сек, с запасом под лимит Telegram).
- `TelegramRetryAfter`: ждём `await asyncio.sleep(e.retry_after)` и **повторяем отправку этому же пользователю**.
- `TelegramForbiddenError`: выставляем `is_blocked = 1` в таблице `users` и двигаемся дальше.
- После успешной отправки или пропуска заблокированного обновляем `last_sent_user_id = current_user_id`.
- При старте бота фоновая задача проверяет наличие записи со статусом `in_progress` и продолжает рассылку с `WHERE is_blocked = 0 AND user_id > last_sent_user_id ORDER BY user_id ASC`.

### Конфигурация и локализация
- `config.py` валидирует все обязательные переменные окружения на старте и падает сразу при ошибке.
- Язык по умолчанию: **`ru`**. Поддерживаются `ru` и `uz`, выбор сохраняется в таблице `users`.

---

## 3. Схема базы данных (SQLite)

### Таблицы

```sql
-- 1. Пользователи
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,              -- Telegram user ID
    username    TEXT,
    full_name   TEXT,
    language    TEXT NOT NULL DEFAULT 'ru' CHECK (language IN ('ru', 'uz')),
    is_blocked  INTEGER NOT NULL DEFAULT 0 CHECK (is_blocked IN (0, 1)),
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Кэш каталога (источник правды — Google Sheets)
CREATE TABLE IF NOT EXISTS products (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id     TEXT NOT NULL UNIQUE,         -- SKU / ID строки из таблицы
    name_ru         TEXT NOT NULL,
    name_uz         TEXT NOT NULL,
    description_ru  TEXT NOT NULL DEFAULT '',
    description_uz  TEXT NOT NULL DEFAULT '',
    price           INTEGER NOT NULL CHECK (price >= 0), -- сумма в сумах (UZS)
    currency        TEXT NOT NULL DEFAULT 'UZS',
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Заявки (источник правды — SQLite)
CREATE TABLE IF NOT EXISTS leads (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL,
    product_id          INTEGER,
    name                TEXT NOT NULL,
    phone               TEXT NOT NULL,
    task                TEXT NOT NULL DEFAULT '',
    budget              TEXT NOT NULL DEFAULT '',
    attachment_file_id  TEXT,
    attachment_type     TEXT CHECK (attachment_type IS NULL OR attachment_type IN ('photo', 'document', 'video', 'voice', 'audio')),
    comment             TEXT NOT NULL DEFAULT '',
    status              TEXT NOT NULL DEFAULT 'new'
                        CHECK (status IN ('new', 'in_progress', 'done', 'cancelled')),
    sheets_sync_status  TEXT NOT NULL DEFAULT 'pending'
                        CHECK (sheets_sync_status IN ('pending', 'synced', 'failed')),
    sheets_retry_count  INTEGER NOT NULL DEFAULT 0,
    sheets_last_error   TEXT,
    sheets_synced_at    TEXT,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (user_id),
    FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE SET NULL
);

-- 4. Платежи (защита от двойного списания/обработки на уровне БД)
CREATE TABLE IF NOT EXISTS payments (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL,
    product_id          INTEGER,
    lead_id             INTEGER,
    provider            TEXT NOT NULL DEFAULT 'paytechuz',
    order_id            TEXT NOT NULL UNIQUE,
    provider_payment_id TEXT UNIQUE,              -- несколько NULL допустимы до ответа шлюза
    amount              INTEGER NOT NULL CHECK (amount > 0),
    currency            TEXT NOT NULL DEFAULT 'UZS',
    status              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'paid', 'failed', 'cancelled', 'refunded')),
    pay_url             TEXT,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    paid_at             TEXT,
    FOREIGN KEY (user_id) REFERENCES users (user_id),
    FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE SET NULL,
    FOREIGN KEY (lead_id) REFERENCES leads (id) ON DELETE SET NULL
);

-- 5. Очередь / прогресс рассылок (возобновление после рестарта)
CREATE TABLE IF NOT EXISTS broadcast_tasks (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id          INTEGER NOT NULL,
    text              TEXT NOT NULL,
    last_sent_user_id INTEGER NOT NULL DEFAULT 0,
    status            TEXT NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending', 'in_progress', 'completed', 'failed', 'cancelled')),
    sent_count        INTEGER NOT NULL DEFAULT 0,
    blocked_count     INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (admin_id) REFERENCES users (user_id)
);

-- Индексы под частые выборки
CREATE INDEX IF NOT EXISTS idx_leads_sync_status
    ON leads (sheets_sync_status, id);
CREATE INDEX IF NOT EXISTS idx_leads_user_id
    ON leads (user_id);
CREATE INDEX IF NOT EXISTS idx_payments_user_status
    ON payments (user_id, status);
CREATE INDEX IF NOT EXISTS idx_users_broadcast
    ON users (is_blocked, user_id);
CREATE INDEX IF NOT EXISTS idx_broadcast_status
    ON broadcast_tasks (status, id);
```

### Плюсы и минусы такой схемы БД

**Плюсы:**
- Минимальный набор из 5 плоских таблиц без лишних связей и ORM-магии — легко читать и отлаживать.
- Гарантии целостности на уровне самого SQLite (`CHECK`, `UNIQUE`, `FOREIGN KEY`), а не только в Python-коде.
- Идемпотентность платежей и безопасный retry заявок в Google Sheets уже встроены в модель данных.
- Локальный кэш каталога (`products`) защищает бот от лагов и лимитов Google Sheets API.
- `last_sent_user_id` + `idx_users_broadcast` позволяют продолжать рассылку после падения без дублей.

**Минусы (осознанные компромиссы для пет-проекта):**
- Нет корзины / нескольких товаров в одном платеже (`1 payment -> 1 product`). Если понадобится корзина, добавится таблица `order_items`.
- Нет отдельных миграций (типа Alembic): на старте используется `CREATE TABLE IF NOT EXISTS`, а изменения схемы на живой БД придётся делать руками через `ALTER TABLE`.
- Хранение сумм в `INTEGER` удобно для сумов (`UZS`), но если появятся валюты с копейками/тийинами, нужно явно зафиксировать множитель (`×100`).
- SQLite не подходит для нескольких параллельных инстансов бота — при масштабировании потребуется переезд на PostgreSQL.

---

## 4. План реализации по этапам

Правила работы:
- **1 этап = 1 законченный сценарий**, не более **3–5 файлов** за этап.
- После каждого этапа — остановка и ожидание подтверждения.
- Соседние файлы без запроса не рефакторим.

### Этап 1. Каркас проекта, конфиг и `.gitignore`
- **Файлы (5):** `.gitignore`, `.env.example`, `requirements.txt`, `config.py`, `main.py`
- **Проверка руками:**
  1. Запустить `python main.py` с пустым/неполным `.env` — убедиться, что бот падает на старте с понятной ошибкой валидации.
  2. Заполнить `BOT_TOKEN` и `ADMIN_IDS`, запустить `python main.py` — убедиться, что бот стартует без ошибок и корректно завершается по `Ctrl+C`.

### Этап 2. База данных SQLite (WAL) и базовые репозитории
- **Файлы (4):** `db/__init__.py`, `db/database.py`, `db/schema.py`, `db/repositories/users.py`
- **Проверка руками:**
  1. Запустить `python main.py` — убедиться, что создаётся файл БД и включён `journal_mode=wal`.
  2. Открыть БД (sqlite3 / DB Browser) — проверить, что все 5 таблиц и индексы созданы с нужными ограничениями.

### Этап 3. Локализация (RU/UZ), `/start` и выбор языка
- **Файлы (5):** `locales/ru.py`, `locales/uz.py`, `keyboards/common.py`, `middlewares/i18n.py`, `handlers/start.py`
- **Проверка руками:**
  1. Отправить `/start` — получить приветствие на `ru` и главное меню с кнопкой переключения языка.
  2. Переключить язык на `UZ`, перезапустить бота и снова нажать кнопку — текст должен остаться на узбекском (читается из SQLite).

### Этап 4. Сквозные middleware: мета-логирование и rate limiting
- **Файлы (3):** `middlewares/logging.py`, `middlewares/throttling.py`, `main.py` (подключение)
- **Проверка руками:**
  1. Нажать несколько команд/кнопок — в консоли только метаданные (`user_id`, action, время), без текстов сообщений и секретов.
  2. Быстро прокликать команду/кнопку подряд — срабатывает ограничение частоты запросов.

### Этап 5. Каталог товаров (из SQLite) + пагинация/карточка товара
- **Файлы (4):** `db/repositories/products.py`, `keyboards/catalog.py`, `handlers/catalog.py`, `main.py` (регистрация роутера)
- **Проверка руками:**
  1. Добавить 2–3 тестовых товара в таблицу `products`, открыть «Каталог» в боте — видны названия и цены на текущем языке (`RU`/`UZ`).
  2. Открыть карточку товара и вернуться назад — навигация работает без ошибок.

### Этап 6. Заявка (FSM) с сохранением в SQLite и уведомлением админу
- **Файлы (5):** `states/lead.py`, `db/repositories/leads.py`, `services/leads.py`, `handlers/lead_fsm.py`, `main.py`
- **Проверка руками:**
  1. Пройти анкету (имя → телефон → комментарий, включая спецсимволы `<b>`, `*`, `=1+1`) — заявка сохраняется в `leads` с `sheets_sync_status='pending'`.
  2. Админу приходит уведомление чистым текстом (без поломки разметки), в логах нет ПДн.

### Этап 7. Google Sheets: фоновая очередь выгрузки заявок (`RAW`) и импорт каталога
- **Файлы (4):** `integrations/sheets.py`, `services/sheets_sync.py`, `handlers/admin.py` (команда/кнопка sync), `main.py`
- **Проверка руками:**
  1. Создать заявку с телефоном `+998901234567` и комментарием `=1+1` — в таблице оба поля записаны буквально как текст, в БД статус сменился на `synced`.
  2. Временно указать неверный ID таблицы — новая заявка остаётся в SQLite со статусом `failed`/`pending` и счётчиком попыток, не теряется.

### Этап 8. Админка (`IsAdmin`) и возобновляемая рассылка (`broadcast_tasks`)
- **Файлы (5):** `filters/admin.py`, `db/repositories/broadcast.py`, `services/broadcast.py`, `handlers/admin.py`, `main.py`
- **Проверка руками:**
  1. С обычного (не админ) аккаунта открыть админ-команду — доступ заблокирован на уровне роутера.
  2. С админ-аккаунта запустить рассылку (тест с 2–3 аккаунтами, один из которых заблокировал бота) — заблокированный получает `is_blocked=1`, `last_sent_user_id` обновляется. При рестарте во время `in_progress` рассылка продолжается с места остановки.

### Этап 9. Оплата: `paytechuz` (sandbox) + встроенный FastAPI webhook
- **Файлы (5):** `integrations/paytech.py`, `db/repositories/payments.py`, `services/payment.py`, `handlers/payment.py`, `main.py`
- **Проверка руками:**
  1. В карточке товара нажать «Оплатить» — в `payments` создаётся запись `pending` с ценой строго из `products`, бот присылает ссылку на оплату (sandbox).
  2. Отправить тестовый webhook дважды с тем же `order_id` — статус меняется на `paid` только 1 раз, второе уведомление пользователю не приходит.
