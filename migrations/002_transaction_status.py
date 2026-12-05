"""Migration 002: add transaction status to support safe cancellation."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_VERSION = "002_transaction_status"


def create_backup(database_path: Path) -> Path:
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / (
        f"{database_path.stem}_pre_transaction_status_{timestamp}.db"
    )

    source = sqlite3.connect(database_path)
    destination = sqlite3.connect(backup_path)

    try:
        source.backup(destination)

        integrity = destination.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(f"Backup integrity failed: {integrity}")

        return backup_path
    finally:
        destination.close()
        source.close()


def migrate(database_path: Path) -> None:
    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database tidak ditemukan: {database_path}"
        )

    backup_path = create_backup(database_path)
    print(f"Backup: {backup_path}")

    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(transaksi)"
            ).fetchall()
        }

        if "status" in columns:
            status_exists = True
        else:
            status_exists = False

        applied = connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (MIGRATION_VERSION,),
        ).fetchone() is not None

        if applied and not status_exists:
            raise RuntimeError(
                "Migrasi tercatat tetapi kolom status tidak ditemukan."
            )

        if not applied and status_exists:
            raise RuntimeError(
                "Kolom status sudah ada tetapi migrasi belum tercatat."
            )

        if applied:
            invalid = connection.execute(
                """
                SELECT COUNT(*)
                FROM transaksi
                WHERE status NOT IN ('COMPLETED', 'CANCELLED')
                   OR status IS NULL
                """
            ).fetchone()[0]

            if invalid:
                raise RuntimeError(
                    f"Ditemukan {invalid} status transaksi tidak valid."
                )

            connection.commit()
            print("Migrasi sudah pernah diterapkan.")
            print("Pemeriksaan status transaksi: OK")
            return

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN status TEXT NOT NULL DEFAULT 'COMPLETED'
            CHECK (status IN ('COMPLETED', 'CANCELLED'))
            """
        )

        connection.execute(
            "INSERT INTO schema_migrations (version) VALUES (?)",
            (MIGRATION_VERSION,),
        )

        invalid = connection.execute(
            """
            SELECT COUNT(*)
            FROM transaksi
            WHERE status != 'COMPLETED'
            """
        ).fetchone()[0]

        if invalid:
            raise RuntimeError(
                "Status default transaksi lama tidak sesuai."
            )

        connection.commit()

        transaction_count = connection.execute(
            "SELECT COUNT(*) FROM transaksi"
        ).fetchone()[0]

        print("Migrasi berhasil.")
        print("Kolom transaksi.status: tersedia")
        print("Status transaksi lama: COMPLETED")
        print(f"Jumlah transaksi: {transaction_count}")

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="SmartPOS transaction status migration"
    )
    parser.add_argument(
        "--database",
        required=True,
        help="Path database SQLite yang akan dimigrasikan",
    )

    arguments = parser.parse_args()
    migrate(Path(arguments.database).resolve())
