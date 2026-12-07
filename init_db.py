"""Membuat schema, mengisi data awal, dan menjalankan migrasi secara aman."""

import argparse
from importlib import import_module
import os
from pathlib import Path
import sqlite3

from database import DATABASE_DIR, DATABASE_PATH

CATEGORIES = [
    "Makanan",
    "Minuman",
    "Alat Tulis",
    "Elektronik",
    "Kebutuhan Harian",
]
PRODUCTS = [
    ("PRD001", "Kopi Susu", "Minuman", 15000, 30),
    ("PRD002", "Americano", "Minuman", 12000, 25),
    ("PRD003", "Air Mineral", "Minuman", 5000, 50),
    ("PRD004", "Roti Cokelat", "Makanan", 8000, 20),
    ("PRD005", "Pulpen", "Alat Tulis", 3000, 100),
    ("PRD006", "Buku Tulis", "Alat Tulis", 7000, 60),
    ("PRD007", "Pensil 2B", "Alat Tulis", 2500, 80),
    ("PRD008", "Penghapus", "Alat Tulis", 2000, 70),
    ("PRD009", "Keyboard USB", "Elektronik", 85000, 12),
    ("PRD010", "Mouse Wireless", "Elektronik", 120000, 8),
    ("PRD011", "Flashdisk 32GB", "Elektronik", 75000, 15),
    ("PRD012", "Mi Instan", "Kebutuhan Harian", 3500, 45),
    ("PRD013", "Tisu Wajah", "Kebutuhan Harian", 11000, 18),
    ("PRD014", "Sabun Mandi", "Kebutuhan Harian", 6000, 35),
    ("PRD015", "Keripik Kentang", "Makanan", 10000, 5),
]

MIGRATION_MODULES = [
    "migrations.001_inventory_ledger",
    "migrations.002_transaction_status",
    "migrations.003_cancellation_audit",
    "migrations.004_discount_pricing",
    "migrations.005_low_stock_threshold",
]


def _resolve_target_db(db_path: Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path).resolve()

    env_db = os.environ.get("SMARTPOS_DB_PATH", "").strip()
    if env_db:
        return Path(env_db).resolve()

    return Path(DATABASE_PATH).resolve()


def _run_migrations(target_db: Path) -> None:
    for module_name in MIGRATION_MODULES:
        migration_module = import_module(module_name)
        migrate_fn = getattr(migration_module, "migrate", None)
        if not callable(migrate_fn):
            raise AttributeError(
                f"Modul migrasi '{module_name}' tidak memiliki fungsi migrate(db_path)."
            )
        migrate_fn(target_db)


def initialize_database(db_path: Path | None = None) -> Path:
    target_db = _resolve_target_db(db_path)
    target_db.parent.mkdir(parents=True, exist_ok=True)
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(target_db)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        # MATERI 3: INSERT data
        connection.executescript(schema)
        for category in CATEGORIES:
            connection.execute(
                "INSERT OR IGNORE INTO kategori (nama_kategori) VALUES (?)",
                (category,),
            )
        for code, name, category, price, stock in PRODUCTS:
            connection.execute(
                """INSERT OR IGNORE INTO produk
                (kode_produk, nama_produk, kategori_id, harga, stok)
                VALUES (?, ?, (SELECT id FROM kategori WHERE nama_kategori = ?), ?, ?)""",
                (code, name, category, price, stock),
            )
        # commit() menyimpan seluruh perubahan secara permanen.
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    _run_migrations(target_db)
    print(f"Database siap: {target_db}")
    return target_db


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inisialisasi database SmartPOS beserta migrasi skema."
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=None,
        help="Path file SQLite target (opsional; default memakai SMARTPOS_DB_PATH atau DATABASE_PATH).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    initialize_database(args.database)
