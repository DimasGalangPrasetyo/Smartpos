"""Fungsi koneksi database SQLite untuk SmartPOS."""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"

_configured_database = os.environ.get("SMARTPOS_DATABASE_PATH")

if _configured_database:
    DATABASE_PATH = Path(_configured_database).expanduser()

    if not DATABASE_PATH.is_absolute():
        DATABASE_PATH = BASE_DIR / DATABASE_PATH
else:
    DATABASE_PATH = DATABASE_DIR / "smartpos.db"


def get_db_connection():
    """Membuka koneksi SQLite dengan dukungan pemilihan database."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection
