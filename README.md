# SmartPOS

SmartPOS adalah aplikasi Point of Sale sederhana berbahasa Indonesia untuk praktikum Flask dan SQLite. Fokusnya adalah CRUD, parameterized query, JOIN, transaksi database, ekspor Excel, dan backup database.

## Pembelajaran dan teknologi

Mahasiswa mempraktikkan SQLite langsung melalui `sqlite3`, Flask, Jinja2, Bootstrap 5, JavaScript Vanilla, dan OpenPyXL. Tidak ada ORM, SQLAlchemy, autentikasi, Node.js, atau database server.

## Instalasi dan menjalankan

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```
atau

```
cd smartpos
source .venv/bin/activate
python init_db.py
python app.py
```

Buka `http://127.0.0.1:5000`. Secret key development dapat diganti dengan environment variable `SMARTPOS_SECRET_KEY`.

## Struktur dan relasi

`app.py` berisi route dan query SQL, `database.py` koneksi, `schema.sql` struktur tabel, `init_db.py` seed, `templates/` tampilan, `static/` CSS/JavaScript, `exports/` laporan, dan `backups/` salinan database.

Relasi: `kategori 1—N produk`, `transaksi 1—N detail_transaksi`, dan `produk 1—N detail_transaksi`. Detail menyimpan snapshot nama serta harga agar riwayat tidak berubah saat produk diedit.

## Penggunaan

Tambahkan kategori/produk melalui menu, lakukan checkout dari Kasir, lihat detail pada Riwayat Transaksi, ekspor memakai filter tanggal, dan buat backup dari menu Backup Database. Kategori/produk yang memiliki penggunaan historis tidak dapat dihapus.

## Query utama

Daftar produk menggunakan `INNER JOIN`, pencarian menggunakan `LIKE` dengan placeholder `?`, dashboard memakai `COUNT`, `SUM`, `ORDER BY`, dan `LIMIT`. Checkout memakai `BEGIN IMMEDIATE`, pengecekan stok, `commit()` atau `rollback()` sehingga perubahan atomik.

## Troubleshooting dan batasan

Jika database belum ada, jalankan `python init_db.py`. Jika dependency belum ada, aktifkan virtual environment dan jalankan instalasi requirements. Aplikasi ditujukan untuk lokal pembelajaran; belum memiliki login, restore backup otomatis, pembayaran online, printer fisik, atau multi-user production hardening.

Referensi: *Automate the Boring Stuff with Python, 3rd Edition*, Chapter 16 — SQLite Databases: https://automatetheboringstuff.com/3e/chapter16.html
