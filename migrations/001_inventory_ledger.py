"""Migration 001: introduce the SmartPOS inventory movement ledger."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_VERSION = "001_inventory_ledger"


def create_backup(database_path: Path) -> Path:
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / (
        f"{database_path.stem}_pre_ledger_{timestamp}.db"
    )

    source = sqlite3.connect(database_path)
    destination = sqlite3.connect(backup_path)

    try:
        source.backup(destination)
        result = destination.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if result != "ok":
            raise RuntimeError(f"Backup integrity failed: {result}")

        return backup_path
    finally:
        destination.close()
        source.close()


def verify_consistency(connection: sqlite3.Connection) -> None:
    mismatches = connection.execute(
        """
        SELECT
            p.id,
            p.nama_produk,
            p.stok,
            COALESCE(SUM(m.quantity_change), 0) AS ledger_stock
        FROM produk AS p
        LEFT JOIN inventory_movements AS m
            ON m.product_id = p.id
        GROUP BY p.id, p.nama_produk, p.stok
        HAVING p.stok != COALESCE(SUM(m.quantity_change), 0)
        """
    ).fetchall()

    if mismatches:
        details = [
            {
                "product_id": row[0],
                "name": row[1],
                "product_stock": row[2],
                "ledger_stock": row[3],
            }
            for row in mismatches
        ]
        raise RuntimeError(f"Stock consistency check failed: {details}")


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

        applied = connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (MIGRATION_VERSION,),
        ).fetchone()

        if applied:
            verify_consistency(connection)
            connection.commit()
            print("Migrasi sudah pernah diterapkan.")
            print("Pemeriksaan konsistensi stok: OK")
            return

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS inventory_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                movement_type TEXT NOT NULL CHECK (
                    movement_type IN (
                        'OPENING_BALANCE',
                        'STOCK_IN',
                        'STOCK_OUT',
                        'ADJUSTMENT',
                        'SALE',
                        'VOID_REVERSAL'
                    )
                ),
                quantity_change INTEGER NOT NULL,
                stock_before INTEGER NOT NULL CHECK (stock_before >= 0),
                stock_after INTEGER NOT NULL CHECK (stock_after >= 0),
                transaction_id INTEGER,
                note TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                CHECK (
                    stock_after = stock_before + quantity_change
                ),

                CHECK (
                    (movement_type = 'OPENING_BALANCE'
                        AND quantity_change >= 0
                        AND stock_before = 0)
                    OR
                    (movement_type = 'STOCK_IN'
                        AND quantity_change > 0)
                    OR
                    (movement_type = 'STOCK_OUT'
                        AND quantity_change < 0)
                    OR
                    (movement_type = 'ADJUSTMENT'
                        AND quantity_change != 0)
                    OR
                    (movement_type = 'SALE'
                        AND quantity_change < 0
                        AND transaction_id IS NOT NULL)
                    OR
                    (movement_type = 'VOID_REVERSAL'
                        AND quantity_change > 0
                        AND transaction_id IS NOT NULL)
                ),

                FOREIGN KEY (product_id)
                    REFERENCES produk(id) ON DELETE RESTRICT,

                FOREIGN KEY (transaction_id)
                    REFERENCES transaksi(id) ON DELETE RESTRICT
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_inventory_product
            ON inventory_movements(product_id, created_at)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_inventory_transaction
            ON inventory_movements(transaction_id)
            """
        )

        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS
                idx_inventory_one_opening_balance
            ON inventory_movements(product_id)
            WHERE movement_type = 'OPENING_BALANCE'
            """
        )

        connection.execute(
            """
            INSERT INTO inventory_movements (
                product_id,
                movement_type,
                quantity_change,
                stock_before,
                stock_after,
                note
            )
            SELECT
                p.id,
                'OPENING_BALANCE',
                p.stok,
                0,
                p.stok,
                'Saldo awal saat migrasi inventory ledger'
            FROM produk AS p
            WHERE NOT EXISTS (
                SELECT 1
                FROM inventory_movements AS m
                WHERE m.product_id = p.id
                  AND m.movement_type = 'OPENING_BALANCE'
            )
            """
        )

        verify_consistency(connection)

        connection.execute(
            "INSERT INTO schema_migrations (version) VALUES (?)",
            (MIGRATION_VERSION,),
        )

        connection.commit()

        print("Migrasi berhasil.")
        print("Tabel inventory_movements: tersedia")
        print("Saldo pembuka: tercatat")
        print("Pemeriksaan konsistensi stok: OK")

        product_count = connection.execute(
            "SELECT COUNT(*) FROM produk"
        ).fetchone()[0]

        movement_count = connection.execute(
            "SELECT COUNT(*) FROM inventory_movements"
        ).fetchone()[0]

        print(f"Jumlah produk: {product_count}")
        print(f"Jumlah pergerakan: {movement_count}")

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="SmartPOS inventory ledger migration"
    )
    parser.add_argument(
        "--database",
        required=True,
        help="Path database SQLite yang akan dimigrasikan",
    )
    arguments = parser.parse_args()

    migrate(Path(arguments.database).resolve())
