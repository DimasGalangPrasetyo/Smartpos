
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import app as smartpos
import database

test_path = (PROJECT_ROOT / "database" / "smartpos_stock_in_test.db").resolve()

if not test_path.exists():
    raise FileNotFoundError(test_path)

database.DATABASE_PATH = test_path
database.DATABASE_DIR = test_path.parent

smartpos.app.config.update(TESTING=True)

client = smartpos.app.test_client()
db = sqlite3.connect(test_path)
db.row_factory = sqlite3.Row

try:
    print("\n=== 1. PERSIAPAN ===")

    product = db.execute(
        """
        SELECT id, nama_produk, stok
        FROM produk
        ORDER BY id
        LIMIT 1
        """
    ).fetchone()

    assert product is not None

    product_id = product["id"]
    stock_before = product["stok"]

    print("Produk:", product["nama_produk"])
    print("Stok sebelum:", stock_before)

    print("\n=== 2. STOK MASUK BERHASIL ===")

    quantity = 7

    response = client.post(
        "/inventaris/masuk",
        data={
            "product_id": str(product_id),
            "quantity": str(quantity),
            "note": "Pengujian penerimaan barang",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert "/inventaris" in response.location

    updated_product = db.execute(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    ).fetchone()

    movement = db.execute(
        """
        SELECT *
        FROM inventory_movements
        WHERE product_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (product_id,),
    ).fetchone()

    assert updated_product["stok"] == stock_before + quantity
    assert movement["movement_type"] == "STOCK_IN"
    assert movement["quantity_change"] == quantity
    assert movement["stock_before"] == stock_before
    assert movement["stock_after"] == stock_before + quantity
    assert movement["note"] == "Pengujian penerimaan barang"

    print("PASS: Stok bertambah.")
    print("PASS: Ledger mencatat STOCK_IN.")
    print("Stok sesudah:", updated_product["stok"])

    print("\n=== 3. VALIDASI STOK MASUK GAGAL ===")

    stock_before_failure = updated_product["stok"]

    movement_count_before = db.execute(
        """
        SELECT COUNT(*)
        FROM inventory_movements
        WHERE product_id = ?
        """,
        (product_id,),
    ).fetchone()[0]

    response = client.post(
        "/inventaris/masuk",
        data={
            "product_id": str(product_id),
            "quantity": "0",
            "note": "Pengujian kuantitas tidak valid",
        },
        follow_redirects=False,
    )

    assert response.status_code == 200

    stock_after_failure = db.execute(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    ).fetchone()["stok"]

    movement_count_after = db.execute(
        """
        SELECT COUNT(*)
        FROM inventory_movements
        WHERE product_id = ?
        """,
        (product_id,),
    ).fetchone()[0]

    assert stock_after_failure == stock_before_failure
    assert movement_count_after == movement_count_before

    print("PASS: Kuantitas nol ditolak.")
    print("PASS: Stok dan ledger tidak berubah.")

    print("\n=== 4. KONSISTENSI DATABASE ===")

    mismatches = db.execute(
        """
        SELECT
            p.id,
            p.nama_produk,
            p.stok,
            COALESCE(SUM(m.quantity_change), 0) AS ledger_stock
        FROM produk p
        LEFT JOIN inventory_movements m
            ON m.product_id = p.id
        GROUP BY p.id
        HAVING p.stok != ledger_stock
        """
    ).fetchall()

    assert not mismatches, [dict(row) for row in mismatches]

    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()

    assert integrity == "ok"
    assert not foreign_keys

    print("PASS: Stok sesuai ledger.")
    print("SQLite integrity:", integrity)
    print("Foreign key violations:", len(foreign_keys))

    print("\n=== HASIL ===")
    print("SELURUH PENGUJIAN STOK MASUK BERHASIL.")

finally:
    db.close()
