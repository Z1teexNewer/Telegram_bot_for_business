from __future__ import annotations

INIT_PRAGMAS: tuple[str, ...] = (
    "PRAGMA journal_mode = WAL;",
    "PRAGMA busy_timeout = 5000;",
    "PRAGMA foreign_keys = ON;",
)

SESSION_PRAGMAS: tuple[str, ...] = (
    "PRAGMA busy_timeout = 5000;",
    "PRAGMA foreign_keys = ON;",
)

SCHEMA_SQL = """
-- 1. Пользователи
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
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
    external_id     TEXT NOT NULL UNIQUE,
    name_ru         TEXT NOT NULL,
    name_uz         TEXT NOT NULL,
    description_ru  TEXT NOT NULL DEFAULT '',
    description_uz  TEXT NOT NULL DEFAULT '',
    price           INTEGER NOT NULL CHECK (price >= 0),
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
    attachment_type     TEXT CHECK (
        attachment_type IS NULL
        OR attachment_type IN ('photo', 'document', 'video', 'voice', 'audio')
    ),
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

-- 4. Платежи (защита от двойной обработки на уровне БД)
CREATE TABLE IF NOT EXISTS payments (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL,
    product_id          INTEGER,
    lead_id             INTEGER,
    provider            TEXT NOT NULL DEFAULT 'paytechuz',
    order_id            TEXT NOT NULL UNIQUE,
    provider_payment_id TEXT UNIQUE,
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
"""
