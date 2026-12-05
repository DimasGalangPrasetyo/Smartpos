import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import sqlite3

import database
import app as smartpos

test_path = Path("database/smartpos_app_test.db").resolve()

database.DATABASE_PATH = test_path
database.DATABASE_DIR = test_path.parent

smartpos.app.config.update(
    TESTING=True,
    WTF_CSRF_ENABLED=False,
)

client = smartpos.app.test_client()
db = sqlite3.connect(test_path)
db.row_factory = sqlite3.Row

try:
    print("\n=== 1. PERSIAPAN ===")

    category = db.execute("SELECT id FROM kategori ORDER BY id LIMIT 1").fetchone()

    product = db.execute(
        "SELECT id, stok, harga FROM produk ORDER BY id LIMIT 1"
    ).fetchone()

    assert category is not None
    assert product is not None

    category_id = category["id"]
    product_id = product["id"]
    original_stock = product["stok"]
    price = product["harga"]

    print("Kategori:", category_id)
    print("Produk pengujian checkout:", product_id)
    print("Stok awal:", original_stock)

    print("\n=== 2. TAMBAH PRODUK STOK NOL ===")

    response = client.post(
        "/produk/tambah",
        data={
            "kode_produk": "TEST-LEDGER-001",
            "nama_produk": "Produk Uji Ledger",
            "kategori_id": str(category_id),
            "harga": "10000",
            "stok": "0",
        },
        follow_redirects=True,
    )

    test_product = db.execute(
        """
        SELECT id, stok
        FROM produk
        WHERE kode_produk = ?
        """,
        ("TEST-LEDGER-001",),
    ).fetchone()

    assert test_product is not None
    assert test_product["stok"] == 0

    opening = db.execute(
        """
        SELECT movement_type, quantity_change
        FROM inventory_movements
        WHERE product_id = ?
        """,
        (test_product["id"],),
    ).fetchone()

    assert opening is not None
    assert opening["movement_type"] == "OPENING_BALANCE"
    assert opening["quantity_change"] == 0

    test_product_id = test_product["id"]

    print("PASS: Produk stok nol memiliki OPENING_BALANCE.")

    print("\n=== 3. EDIT PRODUK ===")

    response = client.post(
        f"/produk/edit/{product_id}",
        data={
            "nama_produk": "Produk Uji Edit",
            "kategori_id": str(category_id),
            "harga": str(price + 1000),
        },
        follow_redirects=True,
    )

    edited = db.execute(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    ).fetchone()

    assert edited["stok"] == original_stock

    price = price + 1000

    print("PASS: Edit informasi tidak mengubah stok.")

    print("\n=== 4. CHECKOUT BERHASIL ===")

    quantity = 1
    payment = price * quantity

    response = client.post(
        "/kasir/checkout",
        data={
            "items": f"{product_id}:{quantity}",
            "jumlah_bayar": str(payment),
        },
        follow_redirects=False,
    )

    assert response.status_code == 302

    db.commit()

    after_sale = db.execute(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    ).fetchone()

    sale = db.execute(
        """
        SELECT movement_type, quantity_change, transaction_id
        FROM inventory_movements
        WHERE product_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (product_id,),
    ).fetchone()

    assert after_sale["stok"] == original_stock - quantity
    assert sale is not None
    assert sale["movement_type"] == "SALE"
    assert sale["quantity_change"] == -quantity
    assert sale["transaction_id"] is not None

    transaction_id = sale["transaction_id"]

    print("PASS: Checkout mengurangi stok dan mencatat SALE.")
    print("ID transaksi:", transaction_id)

    print("\n=== 5. CHECKOUT GAGAL ===")

    stock_before_failed_checkout = after_sale["stok"]

    response = client.post(
        "/kasir/checkout",
        data={
            "items": f"{product_id}:1",
            "jumlah_bayar": "0",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302

    db.commit()

    stock_after_failed_checkout = db.execute(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    ).fetchone()["stok"]

    failed_transaction_count = db.execute(
        """
        SELECT COUNT(*)
        FROM transaksi
        WHERE id > ?
        """,
        (transaction_id,),
    ).fetchone()[0]

    failed_sale_count = db.execute(
        """
        SELECT COUNT(*)
        FROM inventory_movements
        WHERE product_id = ?
          AND id > (
              SELECT MAX(id)
              FROM inventory_movements
              WHERE product_id = ?
                AND movement_type = 'SALE'
          )
        """,
        (product_id, product_id),
    ).fetchone()[0]

    assert stock_after_failed_checkout == stock_before_failed_checkout
    assert failed_transaction_count == 0
    assert failed_sale_count == 0

    print("PASS: Checkout gagal tidak mengubah stok atau membuat transaksi.")

    print("\n=== 6. KONSISTENSI LEDGER ===")

    mismatches = db.execute("""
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
        """).fetchall()

    assert not mismatches, [dict(row) for row in mismatches]

    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()

    assert integrity == "ok"
    assert not foreign_keys

    print("PASS: Seluruh stok konsisten dengan ledger.")
    print("SQLite integrity:", integrity)
    print("Foreign key violations:", len(foreign_keys))

    print("\n=== HASIL ===")
    print("SELURUH PENGUJIAN BERHASIL.")

finally:
    db.close()
