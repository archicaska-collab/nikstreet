"""Подключение к SQLite и схема базы данных."""
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("NIKSTREET_DB", str(BASE_DIR / "nikstreet.db"))
UPLOAD_DIR = Path(os.environ.get("NIKSTREET_UPLOADS", str(BASE_DIR / "uploads")))

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    category     TEXT NOT NULL,
    subcategory  TEXT NOT NULL DEFAULT '',
    collection   TEXT NOT NULL DEFAULT '',
    price        INTEGER NOT NULL CHECK (price >= 0),
    old_price    INTEGER,
    is_new       INTEGER NOT NULL DEFAULT 0,
    is_sale      INTEGER NOT NULL DEFAULT 0,
    active       INTEGER NOT NULL DEFAULT 1,
    colors       TEXT NOT NULL DEFAULT '[]',
    specs        TEXT NOT NULL DEFAULT '[]',
    images       TEXT NOT NULL DEFAULT '[]',
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS product_sizes (
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    size       TEXT NOT NULL,
    stock      INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    PRIMARY KEY (product_id, size)
);
CREATE TABLE IF NOT EXISTS looks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    image       TEXT NOT NULL DEFAULT '',
    product_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS promo_codes (
    code    TEXT PRIMARY KEY,
    percent INTEGER NOT NULL CHECK (percent BETWEEN 1 AND 90),
    active  INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    number        TEXT UNIQUE,
    name          TEXT NOT NULL,
    phone         TEXT NOT NULL,
    email         TEXT NOT NULL,
    delivery      TEXT NOT NULL,
    address       TEXT NOT NULL DEFAULT '',
    payment       TEXT NOT NULL,
    comment       TEXT NOT NULL DEFAULT '',
    promo         TEXT,
    subtotal      INTEGER NOT NULL,
    discount      INTEGER NOT NULL DEFAULT 0,
    delivery_cost INTEGER NOT NULL DEFAULT 0,
    total         INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'new',
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS order_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER,
    name       TEXT NOT NULL,
    size       TEXT NOT NULL,
    color      TEXT NOT NULL DEFAULT '',
    price      INTEGER NOT NULL,
    qty        INTEGER NOT NULL CHECK (qty > 0)
);
CREATE TABLE IF NOT EXISTS site_images (
    key TEXT PRIMARY KEY,
    url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admin_sessions (
    token      TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_products_cat ON products(category, subcategory);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_db():
    """Зависимость FastAPI: отдельное соединение на запрос."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        conn.executescript(SCHEMA)
    finally:
        conn.close()
