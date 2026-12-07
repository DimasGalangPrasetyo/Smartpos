"""SQL-based Business Intelligence for SmartPOS."""

from datetime import timedelta


def build_analytics(db, start_date, end_date):
    """Build BI aggregates for a selected inclusive date range."""

    start_text = start_date.isoformat()
    end_text = end_date.isoformat()

    period_days = (end_date - start_date).days + 1
    previous_end = start_date - timedelta(days=1)
    previous_start = previous_end - timedelta(days=period_days - 1)

    product_columns = {
        row["name"] for row in db.execute("PRAGMA table_info(produk)")
    }
    has_stock_threshold = "stok_minimum" in product_columns
    threshold_expr = "p.stok_minimum" if has_stock_threshold else "5"

    sales = db.execute(
        """
        SELECT
            COUNT(*) AS transaction_count,
            COALESCE(SUM(total_harga), 0) AS net_sales,
            COALESCE(SUM(subtotal_before_discount), 0) AS gross_sales,
            COALESCE(SUM(discount_amount), 0) AS transaction_discount
        FROM transaksi
        WHERE status = 'COMPLETED'
          AND date(tanggal_transaksi) BETWEEN ? AND ?
        """,
        (start_text, end_text),
    ).fetchone()

    product_discount = db.execute(
        """
        SELECT COALESCE(SUM(d.discount_amount), 0)
        FROM detail_transaksi d
        INNER JOIN transaksi t ON t.id = d.transaksi_id
        WHERE t.status = 'COMPLETED'
          AND date(t.tanggal_transaksi) BETWEEN ? AND ?
        """,
        (start_text, end_text),
    ).fetchone()[0]

    cancelled = db.execute(
        """
        SELECT
            COUNT(*) AS transaction_count,
            COALESCE(SUM(total_harga), 0) AS cancelled_value
        FROM transaksi
        WHERE status = 'CANCELLED'
          AND date(tanggal_transaksi) BETWEEN ? AND ?
        """,
        (start_text, end_text),
    ).fetchone()

    previous = db.execute(
        """
        SELECT
            COUNT(*) AS transaction_count,
            COALESCE(SUM(total_harga), 0) AS net_sales
        FROM transaksi
        WHERE status = 'COMPLETED'
          AND date(tanggal_transaksi) BETWEEN ? AND ?
        """,
        (previous_start.isoformat(), previous_end.isoformat()),
    ).fetchone()

    daily_rows = db.execute(
        """
        SELECT
            date(tanggal_transaksi) AS sales_date,
            COALESCE(SUM(total_harga), 0) AS net_sales
        FROM transaksi
        WHERE status = 'COMPLETED'
          AND date(tanggal_transaksi) BETWEEN ? AND ?
        GROUP BY date(tanggal_transaksi)
        ORDER BY sales_date
        """,
        (start_text, end_text),
    ).fetchall()

    daily_lookup = {
        row["sales_date"]: row["net_sales"] for row in daily_rows
    }

    chart_labels = []
    chart_values = []
    current_day = start_date

    while current_day <= end_date:
        day_text = current_day.isoformat()
        chart_labels.append(current_day.strftime("%d/%m"))
        chart_values.append(int(daily_lookup.get(day_text, 0)))
        current_day += timedelta(days=1)

    top_products = db.execute(
        """
        SELECT
            d.produk_id,
            d.nama_produk,
            SUM(d.jumlah) AS quantity_sold,
            SUM(d.subtotal_after_discount) AS product_revenue
        FROM detail_transaksi d
        INNER JOIN transaksi t ON t.id = d.transaksi_id
        WHERE t.status = 'COMPLETED'
          AND date(t.tanggal_transaksi) BETWEEN ? AND ?
        GROUP BY d.produk_id, d.nama_produk
        ORDER BY quantity_sold DESC, product_revenue DESC, d.nama_produk
        LIMIT 10
        """,
        (start_text, end_text),
    ).fetchall()

    inventory = db.execute(
        f"""
        SELECT
            COUNT(*) AS total_products,
            COALESCE(SUM(p.stok), 0) AS total_stock,
            COALESCE(SUM(CASE WHEN p.stok = 0 THEN 1 ELSE 0 END), 0)
                AS out_of_stock,
            COALESCE(
                SUM(CASE WHEN p.stok > 0 AND p.stok <= {threshold_expr}
                         THEN 1 ELSE 0 END),
                0
            ) AS low_stock
        FROM produk p
        """
    ).fetchone()

    lowest_stock = db.execute(
        f"""
        SELECT
            p.id,
            p.kode_produk,
            p.nama_produk,
            p.stok,
            {threshold_expr} AS stok_minimum,
            k.nama_kategori
        FROM produk p
        INNER JOIN kategori k ON k.id = p.kategori_id
        ORDER BY p.stok ASC, p.nama_produk ASC
        LIMIT 10
        """
    ).fetchall()

    movements = db.execute(
        """
        SELECT
            movement_type,
            COUNT(*) AS movement_count,
            COALESCE(SUM(quantity_change), 0) AS net_quantity
        FROM inventory_movements
        WHERE date(created_at) BETWEEN ? AND ?
        GROUP BY movement_type
        ORDER BY movement_type
        """,
        (start_text, end_text),
    ).fetchall()

    transaction_discount = int(sales["transaction_discount"] or 0)
    product_discount = int(product_discount or 0)
    total_discount = transaction_discount + product_discount
    gross_sales = int(sales["gross_sales"] or 0)
    net_sales = int(sales["net_sales"] or 0)
    transaction_count = int(sales["transaction_count"] or 0)
    previous_sales = int(previous["net_sales"] or 0)

    if previous_sales:
        sales_change_percent = (
            (net_sales - previous_sales) / previous_sales
        ) * 100
    elif net_sales:
        sales_change_percent = None
    else:
        sales_change_percent = 0

    average_transaction = (
        net_sales // transaction_count if transaction_count else 0
    )

    return {
        "start_date": start_text,
        "end_date": end_text,
        "period_days": period_days,
        "previous_start": previous_start.isoformat(),
        "previous_end": previous_end.isoformat(),
        "gross_sales": gross_sales,
        "net_sales": net_sales,
        "total_discount": total_discount,
        "product_discount": product_discount,
        "transaction_discount": transaction_discount,
        "transaction_count": transaction_count,
        "average_transaction": average_transaction,
        "cancelled_count": int(cancelled["transaction_count"] or 0),
        "cancelled_value": int(cancelled["cancelled_value"] or 0),
        "previous_sales": previous_sales,
        "sales_change_percent": sales_change_percent,
        "chart_labels": chart_labels,
        "chart_values": chart_values,
        "top_products": top_products,
        "inventory": inventory,
        "lowest_stock": lowest_stock,
        "movements": movements,
        "has_stock_threshold": has_stock_threshold,
    }
