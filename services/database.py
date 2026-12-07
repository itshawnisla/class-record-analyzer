"""Opens SQLite connections and creates the tables."""

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def default_path() -> str:
    return os.getenv("DATABASE_PATH") or str(ROOT / "data" / "gradebook.db")


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")  # SQLite leaves this off by default
    return db


def create_tables(db: sqlite3.Connection) -> None:
    db.executescript((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))


def is_empty(db: sqlite3.Connection) -> bool:
    return db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
