import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import sqlite3

import database

TEST_PATH = PROJECT_ROOT / "database" / "smartpos_regression_test.db"

if not TEST_PATH.is_file():
    raise FileNotFoundError(f"Database regresi tidak ditemukan: {TEST_PATH}")

database.DATABASE_PATH = TEST_PATH
database.DATABASE_DIR = TEST_PATH.parent

import app as smartpos

smartpos.app.config.update(
    TESTING=True,
    WTF_CSRF_ENABLED=False,
)

client = smartpos.app.test_client()


def connect():
    connection = sqlite3.connect(TEST_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def fetch_one(query, parameters=()):
    with connect() as db:
        return db.execute(query, parameters).fetchone()


def fetch_value(query, parameters=()):
    with connect() as db:
        return db.execute(query, parameters).fetchone()[0]


def add_test_product(category_id, code, name, stock, price=10000):
    response = client.post(
        "/produk/tambah",
        data={
            "kode_produk": code,
            "nama_produk": name,
            "kategori_id": str(category_id),
            "harga": str(price),
            "stok": str(stock),
            "stok_minimum": "5",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302, (
        f"Gagal menambahkan {code}. "
        f"HTTP {response.status_code}, lokasi: {response.location}"
    )

    product = fetch_one(
        "SELECT id, stok, harga FROM produk WHERE kode_produk = ?",
        (code,),
    )

    assert product is not None, f"Produk {code} tidak ditemukan."

    return product


def get_or_add_test_product(category_id, code, name, stock, price=10000):
    existing = fetch_one(
        "SELECT id, stok, harga FROM produk WHERE kode_produk = ?",
        (code,),
    )

    if existing is not None:
        print(f"Gunakan produk pengujian yang sudah ada: {code}")
        return existing

    return add_test_product(category_id, code, name, stock, price)


try:
    print("\n=== 1. PERSIAPAN ===")

    category = fetch_one("SELECT id FROM kategori ORDER BY id LIMIT 1")

    assert category is not None, "Kategori tidak ditemukan."

    category_id = category["id"]

    test_codes = (
        "REGRESSION-FIXED-LEDGER-ZERO",
        "REGRESSION-FIXED-CHECKOUT-001",
    )

    print("Kategori pengujian:", category_id)
    print("Database:", TEST_PATH)

    print("\n=== 2. PRODUK DENGAN STOK NOL ===")

    zero_product = get_or_add_test_product(
        category_id,
        "REGRESSION-FIXED-LEDGER-ZERO",
        "Produk Regresi Stok Nol",
        0,
    )

    zero_movement = fetch_one(
        """
        SELECT movement_type, quantity_change
        FROM inventory_movements
        WHERE product_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (zero_product["id"],),
    )

    assert zero_product["stok"] == 0
    assert zero_movement is not None
    assert zero_movement["movement_type"] == "OPENING_BALANCE"
    assert zero_movement["quantity_change"] == 0

    print("PASS: Produk stok nol memiliki OPENING_BALANCE.")

    print("\n=== 3. PRODUK CHECKOUT ===")

    checkout_product = get_or_add_test_product(
        category_id,
        "REGRESSION-FIXED-CHECKOUT-001",
        "Produk Regresi Checkout",
        10,
    )

    product_id = checkout_product["id"]
    original_stock = checkout_product["stok"]
    original_price = checkout_product["harga"]

    assert original_stock > 0, (
        "Stok produk pengujian habis. Tidak dapat menguji checkout."
    )

    print("ID produk:", product_id)
    print("Stok awal:", original_stock)
    print("Harga awal:", original_price)

    print("\n=== 4. EDIT INFORMASI PRODUK ===")

    response = client.post(
        f"/produk/edit/{product_id}",
        data={
            "nama_produk": "Produk Regresi Checkout Diedit",
            "kategori_id": str(category_id),
            "harga": str(original_price + 1000),
            "stok_minimum": "5",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302

    edited = fetch_one(
        "SELECT nama_produk, stok, harga FROM produk WHERE id = ?",
        (product_id,),
    )

    assert edited is not None
    assert edited["stok"] == original_stock
    assert edited["harga"] == original_price + 1000

    price = edited["harga"]

    print("PASS: Edit informasi tidak mengubah stok.")

    print("\n=== 5. CHECKOUT BERHASIL ===")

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

    assert response.status_code == 302, (
        f"Checkout tidak menghasilkan redirect. " f"HTTP {response.status_code}"
    )

    after_sale = fetch_one(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    )

    sale = fetch_one(
        """
        SELECT id, movement_type, quantity_change, transaction_id
        FROM inventory_movements
        WHERE product_id = ?
          AND movement_type = 'SALE'
        ORDER BY id DESC
        LIMIT 1
        """,
        (product_id,),
    )

    assert after_sale is not None
    assert sale is not None
    assert after_sale["stok"] == original_stock - quantity
    assert sale["quantity_change"] == -quantity
    assert sale["transaction_id"] is not None

    transaction_id = sale["transaction_id"]

    transaction = fetch_one(
        """
        SELECT id, status, total_harga
        FROM transaksi
        WHERE id = ?
        """,
        (transaction_id,),
    )

    assert transaction is not None
    assert transaction["status"] == "COMPLETED"
    assert transaction["total_harga"] == price * quantity

    detail = fetch_one(
        """
        SELECT produk_id, jumlah
        FROM detail_transaksi
        WHERE transaksi_id = ?
        """,
        (transaction_id,),
    )

    assert detail is not None
    assert detail["produk_id"] == product_id
    assert detail["jumlah"] == quantity

    print("PASS: Checkout berhasil.")
    print("ID transaksi:", transaction_id)
    print("Status:", transaction["status"])
    print("Stok setelah checkout:", after_sale["stok"])

    print("\n=== 6. CHECKOUT GAGAL ===")

    stock_before_failure = after_sale["stok"]

    transaction_count_before = fetch_value("SELECT COUNT(*) FROM transaksi")

    movement_count_before = fetch_value("SELECT COUNT(*) FROM inventory_movements")

    response = client.post(
        "/kasir/checkout",
        data={
            "items": f"{product_id}:1",
            "jumlah_bayar": "0",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302

    stock_after_failure = fetch_one(
        "SELECT stok FROM produk WHERE id = ?",
        (product_id,),
    )["stok"]

    transaction_count_after = fetch_value("SELECT COUNT(*) FROM transaksi")

    movement_count_after = fetch_value("SELECT COUNT(*) FROM inventory_movements")

    assert stock_after_failure == stock_before_failure
    assert transaction_count_after == transaction_count_before
    assert movement_count_after == movement_count_before

    print("PASS: Checkout gagal tidak mengubah stok, transaksi, atau ledger.")

    print("\n=== 7. KONSISTENSI LEDGER ===")

    with connect() as db:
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

        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]

        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()

    assert not mismatches, [dict(row) for row in mismatches]

    assert integrity == "ok"
    assert not foreign_keys

    print("PASS: Seluruh stok konsisten dengan ledger.")
    print("SQLite integrity:", integrity)
    print("Foreign key violations:", len(foreign_keys))

    print("\n=== HASIL ===")
    print("SELURUH PENGUJIAN INTEGRASI BERHASIL.")

except Exception:
    print("\nPENGUJIAN GAGAL.")
    raise
