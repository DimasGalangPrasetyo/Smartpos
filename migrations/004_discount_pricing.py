"""Migration 004: add immutable discount and pricing snapshots."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_VERSION = "004_discount_pricing"

TRANSACTION_COLUMNS = {
    "subtotal_before_discount",
    "discount_type",
    "discount_value",
    "discount_amount",
}

DETAIL_COLUMNS = {
    "discount_type",
    "discount_value",
    "discount_amount",
    "subtotal_after_discount",
}


def create_backup(database_path: Path) -> Path:
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / (
        f"{database_path.stem}_pre_discount_pricing_{timestamp}.db"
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


def get_columns(connection: sqlite3.Connection, table: str) -> set[str]:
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
        transaction_columns = get_columns(
            connection,
            "transaksi",
        )
        detail_columns = get_columns(
            connection,
            "detail_transaksi",
        )

        if not transaction_columns or not detail_columns:
            raise RuntimeError(
                "Tabel transaksi atau detail_transaksi tidak ditemukan."
            )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        applied = connection.execute(
            """
            SELECT 1
            FROM schema_migrations
            WHERE version = ?
            """,
            (MIGRATION_VERSION,),
        ).fetchone() is not None

        all_columns_exist = (
            TRANSACTION_COLUMNS.issubset(transaction_columns)
            and DETAIL_COLUMNS.issubset(detail_columns)
        )

        any_column_exists = bool(
            TRANSACTION_COLUMNS.intersection(transaction_columns)
            or DETAIL_COLUMNS.intersection(detail_columns)
        )

        if applied:
            if not all_columns_exist:
                raise RuntimeError(
                    "Migrasi tercatat tetapi kolom pricing tidak lengkap."
                )

            print("Migrasi sudah pernah diterapkan.")
            print("Pemeriksaan kolom pricing: OK")
            return

        if any_column_exists:
            raise RuntimeError(
                "Ditemukan sebagian kolom pricing tanpa catatan migrasi. "
                "Pemeriksaan manual diperlukan."
            )

        backup_path = create_backup(database_path)
        print(f"Backup: {backup_path}")

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN subtotal_before_discount
            INTEGER NOT NULL DEFAULT 0
            CHECK (subtotal_before_discount >= 0)
            """
        )

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN discount_type
            TEXT NOT NULL DEFAULT 'NONE'
            CHECK (discount_type IN ('NONE', 'PERCENT', 'FIXED'))
            """
        )

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN discount_value
            INTEGER NOT NULL DEFAULT 0
            CHECK (discount_value >= 0)
            """
        )

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN discount_amount
            INTEGER NOT NULL DEFAULT 0
            CHECK (discount_amount >= 0)
            """
        )

        connection.execute(
            """
            ALTER TABLE detail_transaksi
            ADD COLUMN discount_type
            TEXT NOT NULL DEFAULT 'NONE'
            CHECK (discount_type IN ('NONE', 'PERCENT', 'FIXED'))
            """
        )

        connection.execute(
            """
            ALTER TABLE detail_transaksi
            ADD COLUMN discount_value
            INTEGER NOT NULL DEFAULT 0
            CHECK (discount_value >= 0)
            """
        )

        connection.execute(
            """
            ALTER TABLE detail_transaksi
            ADD COLUMN discount_amount
            INTEGER NOT NULL DEFAULT 0
            CHECK (discount_amount >= 0)
            """
        )

        connection.execute(
            """
            ALTER TABLE detail_transaksi
            ADD COLUMN subtotal_after_discount
            INTEGER NOT NULL DEFAULT 0
            CHECK (subtotal_after_discount >= 0)
            """
        )

        # Historical transactions had no discount.
        # Preserve their original amounts without inventing discount data.
        connection.execute(
            """
            UPDATE transaksi
            SET subtotal_before_discount = total_harga,
                discount_type = 'NONE',
                discount_value = 0,
                discount_amount = 0
            """
        )

        connection.execute(
            """
            UPDATE detail_transaksi
            SET discount_type = 'NONE',
                discount_value = 0,
                discount_amount = 0,
                subtotal_after_discount = subtotal
            """
        )

        connection.execute(
            """
            INSERT INTO schema_migrations (version)
            VALUES (?)
            """,
            (MIGRATION_VERSION,),
        )

        connection.commit()

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if integrity != "ok":
            raise RuntimeError(
                f"Database integrity failed: {integrity}"
            )

        if foreign_key_errors:
            raise RuntimeError(
                f"Ditemukan pelanggaran foreign key: {foreign_key_errors}"
            )

        transaction_count = connection.execute(
            "SELECT COUNT(*) FROM transaksi"
        ).fetchone()[0]

        detail_count = connection.execute(
            "SELECT COUNT(*) FROM detail_transaksi"
        ).fetchone()[0]

        invalid_transactions = connection.execute(
            """
            SELECT COUNT(*)
            FROM transaksi
            WHERE discount_type != 'NONE'
               OR discount_value != 0
               OR discount_amount != 0
               OR subtotal_before_discount != total_harga
            """
        ).fetchone()[0]

        invalid_details = connection.execute(
            """
            SELECT COUNT(*)
            FROM detail_transaksi
            WHERE discount_type != 'NONE'
               OR discount_value != 0
               OR discount_amount != 0
               OR subtotal_after_discount != subtotal
            """
        ).fetchone()[0]

        if invalid_transactions or invalid_details:
            raise RuntimeError(
                "Verifikasi data historis gagal setelah migrasi."
            )

        print("Migrasi berhasil.")
        print("Kolom pricing transaksi: OK")
        print("Kolom pricing detail: OK")
        print(f"Transaksi historis dipertahankan: {transaction_count}")
        print(f"Detail historis dipertahankan: {detail_count}")
        print("Seluruh transaksi historis: tanpa diskon")
        print("Integrity check: OK")
        print("Foreign key check: OK")

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="SmartPOS discount pricing migration"
    )
    parser.add_argument(
        "--database",
        required=True,
        help="Path database SQLite yang akan dimigrasikan",
    )

    arguments = parser.parse_args()
    migrate(Path(arguments.database).resolve())
