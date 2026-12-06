"""Migration 003: add cancellation reason and timestamp audit fields."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_VERSION = "003_cancellation_audit"


def create_backup(database_path: Path) -> Path:
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / (
        f"{database_path.stem}_pre_cancellation_audit_{timestamp}.db"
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


def migrate(database_path: Path) -> None:
    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database tidak ditemukan: {database_path}"
        )

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row

    try:
        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(transaksi)"
            )
        }

        required_columns = {
            "status",
            "cancellation_reason",
            "cancelled_at",
        }

        if "status" not in columns:
            raise RuntimeError(
                "Kolom transaksi.status belum tersedia. "
                "Migrasi 002 harus diterapkan terlebih dahulu."
            )

        has_reason = "cancellation_reason" in columns
        has_timestamp = "cancelled_at" in columns

        applied = connection.execute(
            """
            SELECT 1
            FROM schema_migrations
            WHERE version = ?
            """,
            (MIGRATION_VERSION,),
        ).fetchone() is not None

        if applied:
            if not required_columns.issubset(columns):
                raise RuntimeError(
                    "Migrasi tercatat tetapi kolom audit tidak lengkap."
                )

            print("Migrasi sudah pernah diterapkan.")
            print("Kolom audit pembatalan: OK")
            return

        if has_reason or has_timestamp:
            raise RuntimeError(
                "Ditemukan kolom audit tanpa catatan migrasi. "
                "Pemeriksaan manual diperlukan."
            )

        backup_path = create_backup(database_path)
        print(f"Backup: {backup_path}")

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN cancellation_reason TEXT
            """
        )

        connection.execute(
            """
            ALTER TABLE transaksi
            ADD COLUMN cancelled_at TEXT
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

        print("Migrasi berhasil.")
        print("Kolom cancellation_reason: tersedia")
        print("Kolom cancelled_at: tersedia")
        print(
            "Data pembatalan historis tidak diubah "
            "dan tetap bernilai NULL."
        )

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="SmartPOS cancellation audit migration"
    )
    parser.add_argument(
        "--database",
        required=True,
        help="Path database SQLite yang akan dimigrasikan",
    )

    args = parser.parse_args()
    migrate(Path(args.database).resolve())
