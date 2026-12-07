"""Migration 005: add configurable low-stock threshold per product."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_VERSION = "005_low_stock_threshold"
DEFAULT_STOCK_THRESHOLD = 5


def create_backup(database_path: Path) -> Path:
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / (
        f"{database_path.stem}_pre_low_stock_threshold_{timestamp}.db"
    )

    source = sqlite3.connect(database_path)
    destination = sqlite3.connect(backup_path)

    try:
        source.backup(destination)

        integrity = destination.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"Backup integrity failed: {integrity}"
            )

        return backup_path
    finally:
        destination.close()
        source.close()


def get_columns(
    connection: sqlite3.Connection,
    table: str,
) -> set[str]:
    return {
        row["name"]
        for row in connection.execute(
            f"PRAGMA table_info({table})"
        )
    }


def migrate(database_path: Path) -> None:
    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database tidak ditemukan: {database_path}"
        )

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row

    try:
        product_columns = get_columns(connection, "produk")

        if not product_columns:
            raise RuntimeError("Tabel produk tidak ditemukan.")

        migration_table_exists = connection.execute(
            """
            SELECT 1
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'schema_migrations'
            """
        ).fetchone() is not None

        if migration_table_exists:
            migration_columns = get_columns(
                connection,
                "schema_migrations",
            )

            if not {"version", "applied_at"}.issubset(
                migration_columns
            ):
                raise RuntimeError(
                    "Struktur schema_migrations tidak sesuai."
                )

            applied = connection.execute(
                """
                SELECT 1
                FROM schema_migrations
                WHERE version = ?
                """,
                (MIGRATION_VERSION,),
            ).fetchone() is not None
        else:
            applied = False

        threshold_exists = "stok_minimum" in product_columns

        if applied:
            if not threshold_exists:
                raise RuntimeError(
                    "Migrasi tercatat tetapi kolom stok_minimum "
                    "tidak ditemukan."
                )

            print("Migrasi sudah pernah diterapkan.")
            print("Kolom stok_minimum: OK")
            return

        if threshold_exists:
            raise RuntimeError(
                "Kolom stok_minimum sudah ada tetapi catatan migrasi "
                "belum ditemukan. Pemeriksaan manual diperlukan."
            )

        backup_path = create_backup(database_path)
        print(f"Backup: {backup_path}")

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        connection.execute(
            """
            ALTER TABLE produk
            ADD COLUMN stok_minimum
            INTEGER NOT NULL DEFAULT 5
            CHECK (stok_minimum >= 0)
            """
        )

        connection.execute(
            """
            INSERT INTO schema_migrations (version)
            VALUES (?)
            """,
            (MIGRATION_VERSION,),
        )

        product_count = connection.execute(
            "SELECT COUNT(*) FROM produk"
        ).fetchone()[0]

        invalid_thresholds = connection.execute(
            """
            SELECT COUNT(*)
            FROM produk
            WHERE stok_minimum != ?
               OR stok_minimum < 0
            """,
            (DEFAULT_STOCK_THRESHOLD,),
        ).fetchone()[0]

        if invalid_thresholds:
            raise RuntimeError(
                "Verifikasi batas minimum stok gagal."
            )

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"Database integrity failed: {integrity}"
            )

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_key_errors:
            raise RuntimeError(
                "Ditemukan pelanggaran foreign key: "
                f"{foreign_key_errors}"
            )

        connection.commit()

        print("Migrasi berhasil.")
        print("Kolom stok_minimum: OK")
        print(
            f"Produk lama diperbarui: {product_count}"
        )
        print(
            f"Batas minimum default: {DEFAULT_STOCK_THRESHOLD}"
        )
        print("Integrity check: OK")
        print("Foreign key check: OK")

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="SmartPOS low-stock threshold migration"
    )
    parser.add_argument(
        "--database",
        required=True,
        help="Path database SQLite yang akan dimigrasikan",
    )

    arguments = parser.parse_args()
    migrate(Path(arguments.database).resolve())
