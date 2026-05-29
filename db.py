from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Literal


TxnType = Literal["income", "expense"]


@dataclass(frozen=True)
class Category:
    id: int
    name: str


@dataclass(frozen=True)
class Transaction:
    id: int
    date: str  # ISO YYYY-MM-DD
    type: TxnType
    category_id: int
    category_name: str
    amount: float
    note: str | None


DEFAULT_CATEGORIES_RU = [
    "Зарплата",
    "Продукты",
    "Аренда",
    "Развлечения",
]


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | Path) -> None:
    conn = _connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS categories (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS transactions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              date TEXT NOT NULL,                   -- YYYY-MM-DD
              type TEXT NOT NULL CHECK(type IN ('income','expense')),
              category_id INTEGER NOT NULL,
              amount REAL NOT NULL CHECK(amount >= 0),
              note TEXT,
              FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE RESTRICT
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date);
            CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(type);
            CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category_id);
            """
        )
        # seed categories if empty
        cur = conn.execute("SELECT COUNT(*) AS c FROM categories;")
        if int(cur.fetchone()["c"]) == 0:
            conn.executemany(
                "INSERT INTO categories(name) VALUES (?);",
                [(n,) for n in DEFAULT_CATEGORIES_RU],
            )
        conn.commit()
    finally:
        conn.close()


def list_categories(db_path: str | Path) -> list[Category]:
    conn = _connect(db_path)
    try:
        rows = conn.execute("SELECT id, name FROM categories ORDER BY name;").fetchall()
        return [Category(int(r["id"]), str(r["name"])) for r in rows]
    finally:
        conn.close()


def add_category(db_path: str | Path, name: str) -> int:
    name = name.strip()
    if not name:
        raise ValueError("Название категории не может быть пустым.")
    conn = _connect(db_path)
    try:
        cur = conn.execute("INSERT INTO categories(name) VALUES (?);", (name,))
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def add_transaction(
    db_path: str | Path,
    *,
    date: str,
    type: TxnType,
    category_id: int,
    amount: float,
    note: str | None = None,
) -> int:
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO transactions(date, type, category_id, amount, note)
            VALUES (?,?,?,?,?);
            """,
            (date, type, int(category_id), float(amount), note),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def update_transaction(
    db_path: str | Path,
    *,
    txn_id: int,
    date: str,
    type: TxnType,
    category_id: int,
    amount: float,
    note: str | None = None,
) -> None:
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            UPDATE transactions
            SET date = ?, type = ?, category_id = ?, amount = ?, note = ?
            WHERE id = ?;
            """,
            (date, type, int(category_id), float(amount), note, int(txn_id)),
        )
        conn.commit()
    finally:
        conn.close()


def delete_transaction(db_path: str | Path, txn_id: int) -> None:
    conn = _connect(db_path)
    try:
        conn.execute("DELETE FROM transactions WHERE id = ?;", (int(txn_id),))
        conn.commit()
    finally:
        conn.close()


def list_transactions(
    db_path: str | Path,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    type: TxnType | None = None,
    category_id: int | None = None,
) -> list[Transaction]:
    sql = """
    SELECT
      t.id, t.date, t.type, t.category_id, c.name AS category_name, t.amount, t.note
    FROM transactions t
    JOIN categories c ON c.id = t.category_id
    WHERE 1=1
    """
    params: list[object] = []
    if date_from:
        sql += " AND t.date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND t.date <= ?"
        params.append(date_to)
    if type:
        sql += " AND t.type = ?"
        params.append(type)
    if category_id:
        sql += " AND t.category_id = ?"
        params.append(int(category_id))
    sql += " ORDER BY t.date DESC, t.id DESC"

    conn = _connect(db_path)
    try:
        rows = conn.execute(sql, params).fetchall()
        out: list[Transaction] = []
        for r in rows:
            out.append(
                Transaction(
                    id=int(r["id"]),
                    date=str(r["date"]),
                    type=str(r["type"]),  # type: ignore[assignment]
                    category_id=int(r["category_id"]),
                    category_name=str(r["category_name"]),
                    amount=float(r["amount"]),
                    note=(None if r["note"] is None else str(r["note"])),
                )
            )
        return out
    finally:
        conn.close()


def get_transaction(db_path: str | Path, txn_id: int) -> Transaction | None:
    conn = _connect(db_path)
    try:
        r = conn.execute(
            """
            SELECT
              t.id, t.date, t.type, t.category_id, c.name AS category_name, t.amount, t.note
            FROM transactions t
            JOIN categories c ON c.id = t.category_id
            WHERE t.id = ?;
            """,
            (int(txn_id),),
        ).fetchone()
        if not r:
            return None
        return Transaction(
            id=int(r["id"]),
            date=str(r["date"]),
            type=str(r["type"]),  # type: ignore[assignment]
            category_id=int(r["category_id"]),
            category_name=str(r["category_name"]),
            amount=float(r["amount"]),
            note=(None if r["note"] is None else str(r["note"])),
        )
    finally:
        conn.close()


def category_id_by_name(db_path: str | Path, name: str) -> int | None:
    conn = _connect(db_path)
    try:
        r = conn.execute("SELECT id FROM categories WHERE name = ?;", (name.strip(),)).fetchone()
        return None if not r else int(r["id"])
    finally:
        conn.close()

