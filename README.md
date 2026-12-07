# SmartPOS

## 1. About SmartPOS

SmartPOS adalah aplikasi Point of Sale (POS) berbasis web untuk membantu proses pengelolaan produk, transaksi penjualan, dan pemantauan persediaan.

Proyek ini dikembangkan menggunakan Flask dan SQLite dengan penambahan beberapa fitur untuk meningkatkan pengelolaan stok, transaksi, harga, dan informasi bisnis.

## 2. Developer identity

| Nama                   | NIM       |
| ---------------------- | --------- |
| Dimas Galang Prasetyo  | 312310221 |
| Muh Ilham Wahyu Fajar  | 312310208 |
| Refania Meilani Firdos | 312310173 |

## 3. Tech

- Python
- Flask
- SQLite
- HTML, CSS, JavaScript
- Bootstrap 5
- openpyxl

## 4. Main features

### Fitur Bawaan

Fitur dasar yang sudah tersedia pada proyek awal:

- **Product Management** — mengelola data produk.
- **Category Management** — mengelola kategori produk.
- **Point of Sale** — melakukan transaksi penjualan.
- **Transaction History** — melihat riwayat dan detail transaksi.
- **Excel Export** — mengekspor data ke file Excel.
- **Database Backup** — membuat cadangan database.

### Fitur Tambahan

Fitur yang dikembangkan sebagai penambahan pada proyek:

- **Inventory Movement Management** — mencatat pergerakan stok, seperti stok masuk, stok keluar, penyesuaian, penjualan, dan pembatalan transaksi.
- **Transaction Cancellation & Audit Trail** — menangani pembatalan transaksi serta mencatat aktivitas pembatalan.
- **Advanced Discount & Pricing Engine** — menerapkan perhitungan diskon berdasarkan jenis dan nilai diskon dengan aturan perhitungan harga.
- **Low Stock Alert & Automation** — memberikan peringatan ketika stok produk mencapai atau berada di bawah batas minimum.
- **Business Intelligence & Analytics** — menyajikan ringkasan dan informasi penjualan untuk membantu pemantauan bisnis.

## 5. DB changes

Penyesuaian database dilakukan untuk mendukung fitur tambahan, meliputi:

- Penambahan tabel `inventory_movements` untuk mencatat riwayat pergerakan stok.
- Penambahan status transaksi dan data audit pembatalan.
- Penambahan struktur data untuk mendukung perhitungan diskon.
- Penambahan kolom `stok_minimum` pada data produk.

Perubahan database dikelola melalui file migration di folder `migrations`.

## 6. Important SQL

Beberapa perintah SQL yang digunakan dalam proyek:

- `SELECT` untuk mengambil data.
- `INSERT` untuk menambahkan data.
- `UPDATE` untuk memperbarui data.
- `DELETE` untuk menghapus data.
- `JOIN` untuk menggabungkan data ant tabel.
- `GROUP BY` untuk mengelompokkan data.
- `SUM`, `COUNT`, dan `AVG` untuk perhitungan data.
- `BEGIN`, `COMMIT`, dan `ROLLBACK` untuk mengelola transaksi database.

## 7. Install/run

1. Clone repository.
2. Masuk ke direktori proyek.
3. Buat dan aktifkan virtual environment.
4. Instal dependensi.
5. Inisialisasi database.
6. Jalankan aplikasi.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python init_db.py
python app.py
```

Buka alamat lokal yang ditampilkan Flask pada terminal.

## 8. Tests

Pengujian yang telah dilakukan:

- Python compile check.
- Pricing engine unit test: 20 test berhasil.
- Inventory stock-in integration test.
- Inventory regression integration test.
- Analytics endpoint test: HTTP 200.
- Pemeriksaan integritas SQLite dan foreign key.

## 9. Screenshots

Screenshot akan ditambahkan setelah proses pembaruan tampilan aplikasi selesai.

Simpan gambar pada folder `screenshots/` dengan nama file berikut:

| No. | Halaman                           | File Screenshot        |
| --- | --------------------------------- | ---------------------- |
| 1   | <img width="350" alt="Dashboard" src="https://github.com/user-attachments/assets/3ffe3137-8c3c-4210-9676-c17811603af9" />
                         | `dashboard.png`        |
| 2   | <img width="350" alt="Produk" src="https://github.com/user-attachments/assets/0fa2c70c-6412-49ee-9561-b84dec05a5f1" />

                  | `produk.png`           |
| 3   | <img width="1365" height="680" alt="image" src="https://github.com/user-attachments/assets/579c14d0-de37-4a89-b532-9ca3f1824ec4" />
               | `kategori.png`         |
| 4   | <img width="1347" height="679" alt="image" src="https://github.com/user-attachments/assets/f336d104-7604-4bc2-9d2a-9719110c054d" />
            | `kasir.png`            |
| 5   | <img width="1360" height="680" alt="image" src="https://github.com/user-attachments/assets/611d1d32-6e07-4ecf-8f7b-4d90c94c377d" />
                 | `transaksi.png`        |
| 6   | <img width="1349" height="674" alt="image" src="https://github.com/user-attachments/assets/19ca6282-ac66-463a-b031-970205f9287c" />
                  | `transaksi-detail.png` |
| 7   | <img width="1350" height="674" alt="image" src="https://github.com/user-attachments/assets/8ae7901c-338e-4c62-9a2a-12b28bcff66d" />
              | `inventaris.png`       |
| 8   | <img width="1363" height="679" alt="image" src="https://github.com/user-attachments/assets/31104548-b7b6-473b-b8a7-007534c3034e" />
                        | `stok-masuk.png`       |
| 9   | <img width="1365" height="673" alt="image" src="https://github.com/user-attachments/assets/d1931958-833b-4d30-94e9-54830e5ca0fe" />
                       | `stok-keluar.png`      |
| 10  | <img width="1014" height="62" alt="image" src="https://github.com/user-attachments/assets/c3020edb-99a8-4a90-bbe9-2c745b4532fa" />
           | `low-stock.png`        |
| 11  | <img width="1347" height="675" alt="image" src="https://github.com/user-attachments/assets/b7343070-4a01-4bb5-9227-e28e9bd524a0" />
 | `analytics.png`        |

Struktur folder:

```text
screenshots/
├── dashboard.png
├── produk.png
├── kategori.png
├── kasir.png
├── transaksi.png
├── transaksi-detail.png
├── inventaris.png
├── stok-masuk.png
├── stok-keluar.png
├── low-stock.png
└── analytics.png
```

## 10. Challenges/solutions

| Kendala                                                  | Solusi                                                       |
| -------------------------------------------------------- | ------------------------------------------------------------ |
| Stok produk perlu memiliki riwayat perubahan yang jelas. | Menggunakan inventory ledger untuk mencatat pergerakan stok. |
| Pembatalan transaksi dapat memengaruhi jumlah stok.      | Menambahkan mekanisme pembatalan dan pencatatan audit.       |
| Perhitungan diskon membutuhkan aturan yang konsisten.    | Membuat modul perhitungan harga dan diskon terpisah.         |
| Stok minimum perlu dipantau.                             | Menambahkan batas stok minimum dan peringatan stok rendah.   |
| Data penjualan perlu dirangkum agar mudah dipantau.      | Menambahkan halaman Business Intelligence & Analytics.       |

### Pembagian Tugas

- **Dimas Galang Prasetyo:** Inventory Movement Management, Low Stock Alert & Automation, dan integrasi fitur.
- **Muh Ilham Wahyu Fajar:** Database, inventory ledger, migration, serta Transaction Cancellation & Audit Trail.
- **Refania Meilani Firdos:** Advanced Discount & Pricing Engine, Business Intelligence & Analytics, serta testing dan QA.
