import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from openpyxl import Workbook
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from analytics import build_analytics
from database import BASE_DIR, get_db_connection
from pricing import (
    calculate_line_pricing,
    calculate_transaction_pricing,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SMARTPOS_SECRET_KEY", "smartpos-development-key")
EXPORT_DIR = BASE_DIR / "exports"
BACKUP_DIR = BASE_DIR / "backups"
EXPORT_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)


def rupiah(value):
    return f"Rp{int(value or 0):,}".replace(",", ".")


app.jinja_env.filters["rupiah"] = rupiah


def read_int(form, field, label, minimum=0):
    try:
        value = int(form.get(field, ""))
        if value < minimum:
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa angka minimal {minimum}.")


def record_stock_change(
    db,
    product_id,
    movement_type,
    quantity_change,
    transaction_id=None,
    note=None,
):
    """Mengubah stok dan mencatat pergerakannya dalam transaksi yang sama."""

    allowed_types = {
        "OPENING_BALANCE",
        "STOCK_IN",
        "STOCK_OUT",
        "ADJUSTMENT",
        "SALE",
        "VOID_REVERSAL",
    }

    if movement_type not in allowed_types:
        raise ValueError("Jenis pergerakan stok tidak valid.")

    if not isinstance(quantity_change, int):
        raise ValueError("Perubahan stok harus berupa bilangan bulat.")  # noqa: TRY004

    product = db.execute(
        "SELECT id, stok FROM produk WHERE id = ?",
        (product_id,),
    ).fetchone()

    if product is None:
        raise ValueError("Produk tidak ditemukan.")

    stock_before = product["stok"]
    stock_after = stock_before + quantity_change

    if stock_after < 0:
        raise ValueError("Stok tidak mencukupi.")

    if movement_type == "OPENING_BALANCE":
        if stock_before != 0 or quantity_change < 0:
            raise ValueError("Saldo awal produk tidak valid.")

    elif movement_type == "STOCK_IN" and quantity_change <= 0:
        raise ValueError("Stok masuk harus lebih dari nol.")

    elif movement_type == "STOCK_OUT" and quantity_change >= 0:
        raise ValueError("Stok keluar harus berupa angka negatif.")

    elif movement_type == "ADJUSTMENT" and quantity_change == 0:
        raise ValueError("Penyesuaian stok tidak boleh nol.")

    elif movement_type == "SALE":
        if quantity_change >= 0 or transaction_id is None:
            raise ValueError("Pergerakan penjualan tidak valid.")

    elif movement_type == "VOID_REVERSAL" and (
        quantity_change <= 0 or transaction_id is None
    ):
        raise ValueError("Pembatalan penjualan tidak valid.")

    updated = db.execute(
        """
        UPDATE produk
        SET stok = ?
        WHERE id = ? AND stok = ?
        """,
        (stock_after, product_id, stock_before),
    )

    if updated.rowcount != 1:
        raise ValueError("Stok berubah. Silakan ulangi proses.")

    db.execute(
        """
        INSERT INTO inventory_movements (
            product_id,
            movement_type,
            quantity_change,
            stock_before,
            stock_after,
            transaction_id,
            note
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            product_id,
            movement_type,
            quantity_change,
            stock_before,
            stock_after,
            transaction_id,
            note,
        ),
    )

    return stock_after


def check_transaction_cancellation(db, transaction_id):
    """Memastikan transaksi memiliki ledger penjualan yang lengkap dan konsisten."""

    transaction = db.execute(
        "SELECT id, status FROM transaksi WHERE id = ?",
        (transaction_id,),
    ).fetchone()

    if transaction is None:
        return False, "Transaksi tidak ditemukan.", {}

    if transaction["status"] != "COMPLETED":
        return False, "Hanya transaksi selesai yang dapat dibatalkan.", {}

    details = db.execute(
        """
        SELECT produk_id, SUM(jumlah) AS quantity
        FROM detail_transaksi
        WHERE transaksi_id = ?
        GROUP BY produk_id
        """,
        (transaction_id,),
    ).fetchall()

    if not details:
        return False, "Transaksi tidak memiliki detail produk.", {}

    sales = db.execute(
        """
        SELECT product_id, SUM(-quantity_change) AS quantity
        FROM inventory_movements
        WHERE transaction_id = ?
          AND movement_type = 'SALE'
        GROUP BY product_id
        """,
        (transaction_id,),
    ).fetchall()

    reversals = db.execute(
        """
        SELECT COUNT(*)
        FROM inventory_movements
        WHERE transaction_id = ?
          AND movement_type = 'VOID_REVERSAL'
        """,
        (transaction_id,),
    ).fetchone()[0]

    if reversals:
        return False, "Transaksi sudah memiliki catatan pembatalan.", {}

    expected = {row["produk_id"]: row["quantity"] for row in details}

    recorded = {row["product_id"]: row["quantity"] for row in sales}

    if expected != recorded:
        return (
            False,
            (
                "Ledger penjualan tidak cocok dengan detail transaksi. "
                "Pembatalan ditolak untuk menjaga konsistensi stok."
            ),
            {},
        )

    return True, "Transaksi memenuhi syarat pembatalan.", expected


def transaction_has_status(db):
    """Memeriksa apakah tabel transaksi memiliki kolom status."""

    columns = db.execute("PRAGMA table_info(transaksi)").fetchall()

    return any(column["name"] == "status" for column in columns)


@app.route("/")
def dashboard():
    db = get_db_connection()

    try:
        stats = db.execute("""
            SELECT
                COUNT(*) AS total_produk,
                COALESCE(SUM(stok), 0) AS total_stok
            FROM produk
        """).fetchone()

        today = datetime.now().strftime("%Y-%m-%d")

        has_status = transaction_has_status(db)
        status_filter = " AND status = 'COMPLETED'" if has_status else ""

        today_stats = db.execute(
            f"""
            SELECT
                COUNT(*) AS jumlah,
                COALESCE(SUM(total_harga), 0) AS pendapatan
            FROM transaksi
            WHERE date(tanggal_transaksi) = ?{status_filter}
            """,
            (today,),
        ).fetchone()

        product_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(produk)")
        }
        minimum_expr = "p.stok_minimum" if "stok_minimum" in product_columns else "5"

        low_stock = db.execute(
            f"""
            SELECT p.*, k.nama_kategori, {minimum_expr} AS stok_minimum
            FROM produk p
            INNER JOIN kategori k ON k.id = p.kategori_id
            WHERE p.stok <= {minimum_expr}
            ORDER BY p.stok ASC, p.nama_produk ASC
            """
        ).fetchall()

        latest_select = (
            "SELECT * FROM transaksi"
            if has_status
            else "SELECT *, 'COMPLETED' AS status FROM transaksi"
        )

        latest = db.execute(
            latest_select + " ORDER BY tanggal_transaksi DESC, id DESC LIMIT 5"
        ).fetchall()

    finally:
        db.close()

    return render_template(
        "dashboard.html",
        stats=stats,
        today_stats=today_stats,
        low_stock=low_stock,
        latest=latest,
    )


@app.route("/kategori")
def kategori():
    db = get_db_connection()
    rows = db.execute(
        "SELECT k.*, COUNT(p.id) AS jumlah_produk FROM kategori k LEFT JOIN produk p ON p.kategori_id = k.id GROUP BY k.id ORDER BY k.nama_kategori"
    ).fetchall()
    db.close()
    return render_template("kategori.html", categories=rows)


@app.post("/kategori/tambah")
def kategori_tambah():
    name = request.form.get("nama_kategori", "").strip()
    if not name:
        flash("Nama kategori wajib diisi.", "danger")
    else:
        db = get_db_connection()
        try:
            db.execute("INSERT INTO kategori (nama_kategori) VALUES (?)", (name,))
            db.commit()
            flash("Kategori berhasil ditambahkan.", "success")
        except sqlite3.IntegrityError:
            flash("Nama kategori sudah digunakan.", "danger")
        finally:
            db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/edit/<int:category_id>")
def kategori_edit(category_id):
    name = request.form.get("nama_kategori", "").strip()
    db = get_db_connection()
    try:
        db.execute(
            "UPDATE kategori SET nama_kategori = ? WHERE id = ?", (name, category_id)
        )
        db.commit()
        flash("Kategori berhasil diubah.", "success")
    except sqlite3.IntegrityError:
        flash("Nama kategori kosong atau sudah digunakan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/hapus/<int:category_id>")
def kategori_hapus(category_id):
    db = get_db_connection()
    used = db.execute(
        "SELECT COUNT(*) AS jumlah FROM produk WHERE kategori_id = ?", (category_id,)
    ).fetchone()["jumlah"]
    if used:
        flash("Kategori tidak dapat dihapus karena masih digunakan produk.", "danger")
    else:
        db.execute("DELETE FROM kategori WHERE id = ?", (category_id,))
        db.commit()
        flash("Kategori berhasil dihapus.", "success")
    db.close()
    return redirect(url_for("kategori"))


def product_form(product=None):
    db = get_db_connection()
    categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall()
    db.close()
    return render_template("produk_form.html", product=product, categories=categories)


@app.route("/produk")
def produk():
    keyword = request.args.get("q", "").strip()
    category = request.args.get("kategori", "")
    low = request.args.get("stok_rendah", "")
    sort = request.args.get("sort", "nama")

    allowed = {
        "nama": "p.nama_produk ASC",
        "harga_asc": "p.harga ASC",
        "harga_desc": "p.harga DESC",
        "stok": "p.stok ASC",
    }

    clauses = []
    params = []

    if keyword:
        clauses.append("(p.kode_produk LIKE ? OR p.nama_produk LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])

    if category.isdigit():
        clauses.append("p.kategori_id = ?")
        params.append(int(category))

    if low:
        clauses.append("p.stok <= p.stok_minimum")

    sql = """
        SELECT p.*, k.nama_kategori
        FROM produk p
        INNER JOIN kategori k ON p.kategori_id = k.id
    """

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    sql += " ORDER BY " + allowed.get(sort, allowed["nama"])

    db = get_db_connection()

    try:
        products = db.execute(sql, params).fetchall()

        categories = db.execute(
            "SELECT * FROM kategori ORDER BY nama_kategori"
        ).fetchall()

        return render_template(
            "produk.html",
            products=products,
            categories=categories,
            q=keyword,
            selected_category=category,
            low=low,
            sort=sort,
        )
    finally:
        db.close()


@app.route("/produk/tambah", methods=["GET", "POST"])
def produk_tambah():
    if request.method == "GET":
        return product_form()

    db = None

    try:
        code = request.form.get("kode_produk", "").strip()
        name = request.form.get("nama_produk", "").strip()
        category = read_int(request.form, "kategori_id", "Kategori", 1)
        price = read_int(request.form, "harga", "Harga")
        stock = read_int(request.form, "stok", "Stok")
        stock_threshold = read_int(
            request.form,
            "stok_minimum",
            "Batas minimum stok",
        )

        if not code or not name:
            raise ValueError("Kode dan nama produk wajib diisi.")

        db = get_db_connection()
        db.execute("BEGIN IMMEDIATE")

        cursor = db.execute(
            """
            INSERT INTO produk (
                kode_produk,
                nama_produk,
                kategori_id,
                harga,
                stok,
                stok_minimum
            )
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (
                code,
                name,
                category,
                price,
                stock_threshold,
            ),
        )

        product_id = cursor.lastrowid

        record_stock_change(
            db,
            product_id,
            "OPENING_BALANCE",
            stock,
            note="Saldo awal saat produk ditambahkan",
        )

        db.commit()
        flash("Produk berhasil ditambahkan.", "success")
        return redirect(url_for("produk"))

    except (ValueError, sqlite3.IntegrityError) as error:
        if db is not None:
            db.rollback()

        message = (
            "Kode duplikat atau kategori tidak valid."
            if isinstance(error, sqlite3.IntegrityError)
            else str(error)
        )
        flash("Gagal menambah produk: " + message, "danger")
        return product_form()

    finally:
        if db is not None:
            db.close()


@app.route("/produk/edit/<int:product_id>", methods=["GET", "POST"])
def produk_edit(product_id):
    db = get_db_connection()

    try:
        product = db.execute(
            "SELECT * FROM produk WHERE id = ?",
            (product_id,),
        ).fetchone()

        if not product:
            flash("Produk tidak ditemukan.", "danger")
            return redirect(url_for("produk"))

        if request.method == "GET":
            return product_form(product)

        name = request.form.get("nama_produk", "").strip()
        category = read_int(request.form, "kategori_id", "Kategori", 1)
        price = read_int(request.form, "harga", "Harga")
        stock_threshold = read_int(
            request.form,
            "stok_minimum",
            "Batas minimum stok",
        )

        if not name:
            raise ValueError("Nama produk wajib diisi.")

        db.execute("BEGIN IMMEDIATE")

        updated = db.execute(
            """
            UPDATE produk
            SET nama_produk = ?,
                kategori_id = ?,
                harga = ?,
                stok_minimum = ?
            WHERE id = ?
            """,
            (
                name,
                category,
                price,
                stock_threshold,
                product_id,
            ),
        )

        if updated.rowcount != 1:
            raise ValueError("Produk gagal diperbarui.")

        db.commit()
        flash("Produk berhasil diubah.", "success")
        return redirect(url_for("produk"))

    except (ValueError, sqlite3.IntegrityError) as error:
        db.rollback()
        flash("Gagal mengubah produk: " + str(error), "danger")

        product = db.execute(
            "SELECT * FROM produk WHERE id = ?",
            (product_id,),
        ).fetchone()

        return product_form(product) if product else redirect(url_for("produk"))

    finally:
        db.close()


@app.post("/produk/hapus/<int:product_id>")
def produk_hapus(product_id):
    db = get_db_connection()
    try:
        db.execute("DELETE FROM produk WHERE id = ?", (product_id,))
        db.commit()
        flash("Produk berhasil dihapus.", "success")
    except sqlite3.IntegrityError:
        flash("Produk tidak dapat dihapus karena memiliki riwayat transaksi.", "danger")
    finally:
        db.close()
    return redirect(url_for("produk"))


@app.route("/kasir")
def kasir():
    db = get_db_connection()
    products = db.execute(
        "SELECT * FROM produk WHERE stok > 0 ORDER BY nama_produk"
    ).fetchall()
    db.close()
    return render_template("kasir.html", products=products)


@app.post("/kasir/checkout")
def checkout():
    db = None

    try:
        items = request.form.get("items", "")
        payment = read_int(
            request.form,
            "jumlah_bayar",
            "Jumlah pembayaran",
        )

        requested = {}

        for part in items.split(","):
            if not part:
                continue

            values = part.split(":")

            if len(values) != 2:
                raise ValueError("Format keranjang tidak valid.")

            pid = int(values[0])
            qty = int(values[1])

            if pid <= 0 or qty <= 0:
                raise ValueError("Jumlah pembelian tidak valid.")

            requested[pid] = requested.get(pid, 0) + qty

        if not requested:
            raise ValueError("Keranjang masih kosong.")

        try:
            raw_product_discounts = json.loads(
                request.form.get("product_discounts", "{}")
            )
        except (json.JSONDecodeError, TypeError):
            raise ValueError("Format diskon produk tidak valid.")

        if not isinstance(raw_product_discounts, dict):
            raise ValueError("Data diskon produk tidak valid.")  # noqa: TRY004

        product_discounts = {}

        for raw_pid, config in raw_product_discounts.items():
            if not isinstance(raw_pid, str) or not raw_pid.isdigit():
                raise ValueError("ID produk pada diskon tidak valid.")

            pid = int(raw_pid)

            if pid not in requested:
                raise ValueError("Diskon diberikan kepada produk di luar keranjang.")

            if not isinstance(config, dict):
                raise ValueError("Konfigurasi diskon produk tidak valid.")  # noqa: TRY004

            if set(config) != {"type", "value"}:
                raise ValueError("Format konfigurasi diskon tidak valid.")

            product_discounts[pid] = config

        transaction_discount_type = request.form.get(
            "transaction_discount_type",
            "NONE",
        )

        raw_transaction_discount_value = request.form.get(
            "transaction_discount_value"
        )

        if transaction_discount_type == "NONE" and raw_transaction_discount_value in (None, ""):
            transaction_discount_value = 0
        else:
            transaction_discount_value = read_int(
                request.form,
                "transaction_discount_value",
                "Nilai diskon transaksi",
            )

        db = get_db_connection()
        db.execute("BEGIN IMMEDIATE")

        verified = []
        line_pricings = []

        for pid, qty in requested.items():
            product = db.execute(
                "SELECT * FROM produk WHERE id = ?",
                (pid,),
            ).fetchone()

            if not product:
                raise ValueError("Produk tidak tersedia.")

            if product["stok"] < qty:
                raise ValueError(f"Stok {product['nama_produk']} tidak mencukupi.")

            config = product_discounts.get(
                pid,
                {"type": "NONE", "value": 0},
            )

            line_pricing = calculate_line_pricing(
                unit_price=product["harga"],
                quantity=qty,
                discount_type=config["type"],
                discount_value=config["value"],
            )

            verified.append((product, qty))
            line_pricings.append(line_pricing)

        gross_subtotal = sum(pricing.gross_subtotal for pricing in line_pricings)

        subtotal_after_product_discounts = sum(
            pricing.subtotal_after_discount for pricing in line_pricings
        )

        transaction_pricing = calculate_transaction_pricing(
            subtotal_after_product_discounts=(subtotal_after_product_discounts),
            discount_type=transaction_discount_type,
            discount_value=transaction_discount_value,
        )

        total = transaction_pricing.total_after_discount

        if payment < total:
            raise ValueError("Uang pembayaran kurang dari total transaksi.")

        now = datetime.now()

        code = "TRX-" + now.strftime("%Y%m%d%H%M%S%f")
        transaction_date = now.strftime("%Y-%m-%d %H:%M:%S")

        cursor = db.execute(
            """
            INSERT INTO transaksi (
                kode_transaksi,
                tanggal_transaksi,
                total_harga,
                jumlah_bayar,
                kembalian,
                subtotal_before_discount,
                discount_type,
                discount_value,
                discount_amount
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code,
                transaction_date,
                total,
                payment,
                payment - total,
                gross_subtotal,
                transaction_pricing.discount_type,
                transaction_pricing.discount_value,
                transaction_pricing.discount_amount,
            ),
        )

        transaction_id = cursor.lastrowid

        for (product, qty), line_pricing in zip(
            verified,
            line_pricings,
        ):
            db.execute(
                """
                INSERT INTO detail_transaksi (
                    transaksi_id,
                    produk_id,
                    nama_produk,
                    harga_satuan,
                    jumlah,
                    subtotal,
                    discount_type,
                    discount_value,
                    discount_amount,
                    subtotal_after_discount
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transaction_id,
                    product["id"],
                    product["nama_produk"],
                    line_pricing.unit_price,
                    line_pricing.quantity,
                    line_pricing.gross_subtotal,
                    line_pricing.discount_type,
                    line_pricing.discount_value,
                    line_pricing.discount_amount,
                    line_pricing.subtotal_after_discount,
                ),
            )

            record_stock_change(
                db,
                product["id"],
                "SALE",
                -qty,
                transaction_id=transaction_id,
                note=f"Penjualan {code}",
            )

        db.commit()

        flash("Transaksi berhasil disimpan.", "success")

        return redirect(
            url_for(
                "transaksi_detail",
                transaction_id=transaction_id,
            )
        )

    except Exception as error:  # noqa: BLE001
        if db is not None:
            db.rollback()

        flash("Transaksi gagal: " + str(error), "danger")
        return redirect(url_for("kasir"))

    finally:
        if db is not None:
            db.close()




@app.route("/analitik")
def analytics():
    today = datetime.now().date()
    default_start = today - timedelta(days=29)

    try:
        start_date = (
            datetime.strptime(request.args.get("mulai", default_start.isoformat()), "%Y-%m-%d").date()
        )
        end_date = (
            datetime.strptime(request.args.get("sampai", today.isoformat()), "%Y-%m-%d").date()
        )

        if start_date > end_date:
            raise ValueError("Tanggal mulai tidak boleh melewati tanggal akhir.")

        if (end_date - start_date).days > 365:
            raise ValueError("Rentang analitik maksimal 366 hari.")

    except ValueError as exc:
        flash(str(exc) or "Format tanggal tidak valid.", "danger")
        return redirect(url_for("analytics"))

    db = get_db_connection()
    try:
        analytics_data = build_analytics(db, start_date, end_date)
    finally:
        db.close()

    return render_template(
        "analytics.html",
        analytics=analytics_data,
        start=start_date.isoformat(),
        end=end_date.isoformat(),
    )


@app.route("/inventaris")
def inventaris():
    db = get_db_connection()

    try:
        summary = db.execute("""
            SELECT
                COUNT(*) AS total_produk,
                COALESCE(SUM(stok), 0) AS total_stok,
                COALESCE(
                    SUM(CASE WHEN stok = 0 THEN 1 ELSE 0 END),
                    0
                ) AS stok_kosong,
                COALESCE(
                    SUM(
                        CASE
                            WHEN stok > 0 AND stok <= stok_minimum
                            THEN 1
                            ELSE 0
                        END
                    ),
                    0
                ) AS stok_menipis
            FROM produk
            """).fetchone()

        movements = db.execute("""
            SELECT
                m.id,
                p.kode_produk,
                p.nama_produk,
                m.movement_type,
                m.quantity_change,
                m.stock_before,
                m.stock_after,
                m.note,
                m.created_at,
                t.kode_transaksi
            FROM inventory_movements AS m
            JOIN produk AS p ON p.id = m.product_id
            LEFT JOIN transaksi AS t ON t.id = m.transaction_id
            ORDER BY m.id DESC
            LIMIT 100
            """).fetchall()

        return render_template(
            "inventaris.html",
            summary=summary,
            movements=movements,
        )

    finally:
        db.close()


@app.route("/inventaris/masuk", methods=["GET", "POST"])
def inventaris_masuk():
    db = get_db_connection()

    try:
        if request.method == "POST":
            product_id = read_int(
                request.form,
                "product_id",
                "Produk",
                1,
            )

            quantity = read_int(
                request.form,
                "quantity",
                "Jumlah stok masuk",
                1,
            )

            note = request.form.get("note", "").strip()

            if not note:
                raise ValueError("Keterangan wajib diisi.")

            db.execute("BEGIN IMMEDIATE")

            record_stock_change(
                db,
                product_id,
                "STOCK_IN",
                quantity,
                note=note,
            )

            db.commit()

            flash("Stok masuk berhasil dicatat.", "success")
            return redirect(url_for("inventaris"))

        products = db.execute("""
            SELECT id, kode_produk, nama_produk, stok
            FROM produk
            ORDER BY nama_produk
            """).fetchall()

        return render_template(
            "inventaris_masuk.html",
            products=products,
        )

    except (ValueError, sqlite3.IntegrityError) as error:
        db.rollback()

        flash("Gagal mencatat stok masuk: " + str(error), "danger")

        products = db.execute("""
            SELECT id, kode_produk, nama_produk, stok
            FROM produk
            ORDER BY nama_produk
            """).fetchall()

        return render_template(
            "inventaris_masuk.html",
            products=products,
        )

    finally:
        db.close()


@app.route("/inventaris/keluar", methods=["GET", "POST"])
def inventaris_keluar():
    db = get_db_connection()

    try:
        if request.method == "POST":
            product_id = read_int(
                request.form,
                "product_id",
                "Produk",
                1,
            )

            quantity = read_int(
                request.form,
                "quantity",
                "Jumlah stok keluar",
                1,
            )

            note = request.form.get("note", "").strip()

            if not note:
                raise ValueError("Keterangan wajib diisi.")

            db.execute("BEGIN IMMEDIATE")

            record_stock_change(
                db,
                product_id,
                "STOCK_OUT",
                -quantity,
                note=note,
            )

            db.commit()

            flash("Stok keluar berhasil dicatat.", "success")
            return redirect(url_for("inventaris"))

        products = db.execute("""
            SELECT id, kode_produk, nama_produk, stok
            FROM produk
            ORDER BY nama_produk
            """).fetchall()

        return render_template(
            "inventaris_keluar.html",
            products=products,
        )

    except (ValueError, sqlite3.IntegrityError) as error:
        db.rollback()

        flash("Gagal mencatat stok keluar: " + str(error), "danger")

        products = db.execute("""
            SELECT id, kode_produk, nama_produk, stok
            FROM produk
            ORDER BY nama_produk
            """).fetchall()

        return render_template(
            "inventaris_keluar.html",
            products=products,
        )

    finally:
        db.close()


def transaction_filters():
    code = request.args.get("kode", "").strip()
    start = request.args.get("mulai", "")
    end = request.args.get("sampai", "")
    clauses, params = [], []
    if code:
        clauses.append("kode_transaksi LIKE ?")
        params.append(f"%{code}%")
    if start:
        clauses.append("date(tanggal_transaksi) >= ?")
        params.append(start)
    if end:
        clauses.append("date(tanggal_transaksi) <= ?")
        params.append(end)
    return code, start, end, clauses, params


@app.route("/transaksi")
def transaksi():
    code, start, end, clauses, params = transaction_filters()
    db = get_db_connection()

    try:
        has_status = transaction_has_status(db)

        select_clause = (
            "SELECT * FROM transaksi"
            if has_status
            else "SELECT *, 'COMPLETED' AS status FROM transaksi"
        )

        sql = (
            select_clause
            + ((" WHERE " + " AND ".join(clauses)) if clauses else "")
            + " ORDER BY tanggal_transaksi DESC, id DESC"
        )

        rows = db.execute(sql, params).fetchall()

    finally:
        db.close()

    return render_template(
        "transaksi.html",
        transactions=rows,
        code=code,
        start=start,
        end=end,
    )


@app.route("/transaksi/<int:transaction_id>")
def transaksi_detail(transaction_id):
    db = get_db_connection()

    try:
        transaction = db.execute(
            "SELECT * FROM transaksi WHERE id = ?",
            (transaction_id,),
        ).fetchone()

        if transaction is None:
            flash("Transaksi tidak ditemukan.", "danger")
            return redirect(url_for("transaksi"))

        details = db.execute(
            """
            SELECT d.*, p.kode_produk
            FROM detail_transaksi d
            INNER JOIN produk p ON p.id = d.produk_id
            WHERE d.transaksi_id = ?
            """,
            (transaction_id,),
        ).fetchall()

        product_discount_total = sum(detail["discount_amount"] for detail in details)

        transaction_status = "COMPLETED"
        can_cancel = False

        if "status" in transaction.keys():  # noqa: SIM118
            transaction_status = transaction["status"]

            can_cancel, _, _ = check_transaction_cancellation(
                db,
                transaction_id,
            )

    finally:
        db.close()

    csrf_token = session.setdefault(
        "csrf_token",
        secrets.token_urlsafe(32),
    )

    return render_template(
        "transaksi_detail.html",
        transaction=transaction,
        details=details,
        transaction_status=transaction_status,
        can_cancel=can_cancel,
        csrf_token=csrf_token,
        product_discount_total=product_discount_total,
    )


@app.post("/transaksi/<int:transaction_id>/batal")
def transaksi_batal(transaction_id):
    expected_token = session.get("csrf_token", "")
    submitted_token = request.form.get("csrf_token", "")

    if (
        not expected_token
        or not submitted_token
        or not hmac.compare_digest(expected_token, submitted_token)
    ):
        flash(
            "Permintaan tidak valid. Muat ulang halaman transaksi.",
            "danger",
        )
        return redirect(
            url_for(
                "transaksi_detail",
                transaction_id=transaction_id,
            )
        )

    cancellation_reason = request.form.get(
        "cancellation_reason",
        "",
    ).strip()

    if not cancellation_reason:
        flash("Alasan pembatalan wajib diisi.", "danger")
        return redirect(
            url_for(
                "transaksi_detail",
                transaction_id=transaction_id,
            )
        )

    if len(cancellation_reason) > 500:
        flash(
            "Alasan pembatalan maksimal 500 karakter.",
            "danger",
        )
        return redirect(
            url_for(
                "transaksi_detail",
                transaction_id=transaction_id,
            )
        )

    db = get_db_connection()

    try:
        db.execute("BEGIN IMMEDIATE")

        allowed, message, quantities = check_transaction_cancellation(
            db,
            transaction_id,
        )

        if not allowed:
            raise ValueError(message)

        transaction = db.execute(
            "SELECT kode_transaksi FROM transaksi WHERE id = ?",
            (transaction_id,),
        ).fetchone()

        transaction_code = transaction["kode_transaksi"]
        cancelled_at = datetime.now().astimezone().isoformat(timespec="seconds")

        audit_note = (
            f"Pembatalan transaksi {transaction_code}. "
            f"Alasan: {cancellation_reason}"
        )

        for product_id, quantity in quantities.items():
            record_stock_change(
                db,
                product_id,
                "VOID_REVERSAL",
                quantity,
                transaction_id=transaction_id,
                note=audit_note,
            )

        updated = db.execute(
            """
            UPDATE transaksi
            SET status = 'CANCELLED',
                cancellation_reason = ?,
                cancelled_at = ?
            WHERE id = ? AND status = 'COMPLETED'
            """,
            (
                cancellation_reason,
                cancelled_at,
                transaction_id,
            ),
        )

        if updated.rowcount != 1:
            raise ValueError("Status transaksi berubah. Pembatalan dibatalkan.")

        db.commit()

        flash(
            f"Transaksi {transaction_code} berhasil dibatalkan "
            "dan stok telah dikembalikan.",
            "success",
        )

    except ValueError as error:
        db.rollback()
        flash(str(error), "danger")

    except Exception:
        db.rollback()
        app.logger.exception("Pembatalan transaksi gagal.")
        flash(
            "Pembatalan gagal karena terjadi kesalahan. "
            "Tidak ada perubahan yang disimpan.",
            "danger",
        )

    finally:
        db.close()

    return redirect(
        url_for(
            "transaksi_detail",
            transaction_id=transaction_id,
        )
    )


def make_excel(rows, details):
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Ringkasan Transaksi"
    detail_sheet = workbook.create_sheet("Detail Penjualan")

    # Akumulasi diskon produk berdasarkan kode transaksi.
    product_discounts = {}

    for row in details:
        code = row["kode_transaksi"]
        product_discounts[code] = (
            product_discounts.get(code, 0) + row["product_discount_amount"]
        )

    summary.append(
        [
            "Nomor",
            "Kode transaksi",
            "Tanggal",
            "Subtotal sebelum diskon",
            "Total diskon produk",
            "Jenis diskon transaksi",
            "Nilai diskon transaksi",
            "Nominal diskon transaksi",
            "Total akhir",
            "Jumlah bayar",
            "Kembalian",
            "Status",
            "Alasan pembatalan",
            "Waktu pembatalan",
        ]
    )

    for number, row in enumerate(rows, 1):
        summary.append(
            [
                number,
                row["kode_transaksi"],
                row["tanggal_transaksi"],
                row["subtotal_before_discount"],
                product_discounts.get(row["kode_transaksi"], 0),
                row["discount_type"],
                row["discount_value"],
                row["discount_amount"],
                row["total_harga"],
                row["jumlah_bayar"],
                row["kembalian"],
                row["status"],
                row["cancellation_reason"],
                row["cancelled_at"],
            ]
        )

    detail_sheet.append(
        [
            "Kode transaksi",
            "Tanggal",
            "Nama produk",
            "Harga satuan",
            "Jumlah",
            "Subtotal sebelum diskon",
            "Jenis diskon produk",
            "Nilai diskon produk",
            "Nominal diskon produk",
            "Subtotal setelah diskon",
            "Status",
            "Alasan pembatalan",
            "Waktu pembatalan",
        ]
    )

    for row in details:
        detail_sheet.append(
            [
                row["kode_transaksi"],
                row["tanggal_transaksi"],
                row["nama_produk"],
                row["harga_satuan"],
                row["jumlah"],
                row["subtotal"],
                row["product_discount_type"],
                row["product_discount_value"],
                row["product_discount_amount"],
                row["subtotal_after_discount"],
                row["status"],
                row["cancellation_reason"],
                row["cancelled_at"],
            ]
        )

    header_fill = PatternFill("solid", fgColor="173B63")
    thin = Side(style="thin", color="B7C4D3")

    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions

        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.border = Border(bottom=thin)

        for column in sheet.columns:
            sheet.column_dimensions[get_column_letter(column[0].column)].width = min(
                max(
                    max(len(str(cell.value or "")) for cell in column) + 2,
                    12,
                ),
                30,
            )

        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.border = Border(bottom=thin)

    # Format mata uang pada ringkasan.
    for column_index in (4, 5, 8, 9, 10, 11):
        for row in summary.iter_rows(
            min_row=2,
            min_col=column_index,
            max_col=column_index,
        ):
            row[0].number_format = '"Rp"#,##0'

    # Format mata uang pada detail penjualan.
    for column_index in (4, 6, 9, 10):
        for row in detail_sheet.iter_rows(
            min_row=2,
            min_col=column_index,
            max_col=column_index,
        ):
            row[0].number_format = '"Rp"#,##0'

    last_data_row = summary.max_row
    total_row = last_data_row + 2

    summary.cell(total_row, 8, "Total pendapatan")

    if last_data_row >= 2:
        formula = f'=SUMIF(L2:L{last_data_row},"COMPLETED",' f"I2:I{last_data_row})"
    else:
        formula = "=0"

    summary.cell(total_row, 9, formula)
    summary.cell(total_row, 9).number_format = '"Rp"#,##0'

    filename = "laporan_penjualan_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".xlsx"

    path = EXPORT_DIR / filename
    workbook.save(path)

    return filename


@app.route("/transaksi/export")
def export_excel():
    _, _, _, clauses, params = transaction_filters()
    db = get_db_connection()

    try:
        has_status = transaction_has_status(db)

        select_clause = (
            "SELECT * FROM transaksi"
            if has_status
            else "SELECT *, 'COMPLETED' AS status FROM transaksi"
        )

        sql = (
            select_clause
            + ((" WHERE " + " AND ".join(clauses)) if clauses else "")
            + " ORDER BY tanggal_transaksi DESC, id DESC"
        )

        rows = db.execute(sql, params).fetchall()
        ids = [row["id"] for row in rows]

        details = []

        if ids:
            placeholders = ",".join("?" * len(ids))
            status_expression = "t.status" if has_status else "'COMPLETED' AS status"

            details = db.execute(
                f"""
                SELECT
                    t.kode_transaksi,
                    t.tanggal_transaksi,
                    d.nama_produk,
                    d.harga_satuan,
                    d.jumlah,
                    d.subtotal,
                    d.discount_type AS product_discount_type,
                    d.discount_value AS product_discount_value,
                    d.discount_amount AS product_discount_amount,
                    d.subtotal_after_discount,
                    {status_expression},
                    t.cancellation_reason,
                    t.cancelled_at
                FROM detail_transaksi d
                INNER JOIN transaksi t
                    ON t.id = d.transaksi_id
                WHERE t.id IN ({placeholders})
                ORDER BY t.tanggal_transaksi DESC, t.id DESC, d.id ASC
                """,
                ids,
            ).fetchall()

    finally:
        db.close()

    filename = make_excel(rows, details)

    return send_from_directory(
        EXPORT_DIR,
        filename,
        as_attachment=True,
    )


@app.route("/backup")
def backup():
    files = sorted(
        [p for p in BACKUP_DIR.iterdir() if p.is_file() and p.suffix == ".db"],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return render_template("backup.html", files=files)


@app.post("/backup/create")
def backup_create():
    filename = "smartpos_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".db"
    target = BACKUP_DIR / filename
    source = get_db_connection()
    destination = sqlite3.connect(target)
    try:
        source.backup(destination)
        flash("Backup berhasil dibuat.", "success")
    finally:
        destination.close()
        source.close()
    return redirect(url_for("backup"))


@app.get("/backup/download/<path:filename>")
def backup_download(filename):
    if Path(filename).name != filename or not filename.endswith(".db"):
        return "Nama file tidak valid", 400
    return send_from_directory(BACKUP_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
