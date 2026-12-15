"""З'єднання SQLite, створення структури та межі транзакцій."""
from contextlib import contextmanager
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
    name_key TEXT NOT NULL UNIQUE,
    rate INTEGER NOT NULL CHECK (rate BETWEEN 1 AND 10000000)
);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE CHECK (length(code) BETWEEN 2 AND 20)
);
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE RESTRICT,
    label TEXT NOT NULL,
    rate INTEGER NOT NULL CHECK (rate BETWEEN 1 AND 10000000),
    gross INTEGER NOT NULL CHECK (gross BETWEEN 1 AND 10000000),
    tare INTEGER NOT NULL CHECK (tare >= 0 AND tare < gross),
    created TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('DRAFT','ACCEPTED','PAID','VOID')),
    CHECK ((gross - tare) * rate >= 500)
);
CREATE TABLE IF NOT EXISTS payouts (
    receipt_id INTEGER PRIMARY KEY REFERENCES receipts(id) ON DELETE RESTRICT,
    amount INTEGER NOT NULL CHECK (amount > 0),
    paid_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS by_day ON receipts(created);
CREATE INDEX IF NOT EXISTS by_state ON receipts(state, created);
CREATE INDEX IF NOT EXISTS by_kind ON receipts(material_id);
CREATE INDEX IF NOT EXISTS by_supplier ON receipts(supplier_id);
"""


def open_db(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None, timeout=3)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.create_function("fold", 1, str.casefold)
        db.executescript(SCHEMA)
        return db
    except BaseException:
        db.close()
        raise


@contextmanager
def writing(db: sqlite3.Connection):
    """Захопити право запису до перевірки стану, скасувати всі кроки при помилці."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
