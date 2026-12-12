---
title: Peringkat jurnal (Scopus dan SINTA)
description: Cara CiteNalar menampilkan kuartil Scopus Q1–Q4 dan peringkat SINTA 1–6, dari mana datanya, dan batasannya.
order: 6
---

Di **Pencarian**, **Rekomendasi sitasi**, dan panel detail **Verifikasi**, setiap jurnal bisa diberi label:

- **Scopus Q1–Q4**: kuartil terbaik jurnal di kategori Scopus-nya menurut SCImago (SJR Best Quartile).
- **SINTA 1–6**: peringkat akreditasi jurnal nasional menurut laman SINTA.

Kedua label juga bisa dipakai untuk menyaring hasil, misalnya hanya Q1–Q2 atau hanya SINTA 1–2. Ada juga pilihan **Tanpa peringkat** untuk jurnal yang tidak punya keduanya.

Peringkat menilai **jurnalnya**, bukan kebenaran isi artikel atau kecocokannya dengan klaim Anda. Artikel di jurnal Q1 tetap bisa tidak mendukung klaim.

## Kuartil Scopus: impor data SJR sekali setahun

CiteNalar tidak mengunduh data SCImago secara otomatis, karena SCImago tidak mengizinkan pengunduhan otomatis halaman ekspornya. Caranya:

1. Buka **Pengaturan › Peringkat jurnal**, lalu tekan **Buka SCImago**.
2. Di scimagojr.com, buka **Journal Rankings** dan tekan **Download data**. Berkasnya berformat CSV.
3. Kembali ke CiteNalar, tekan **Impor CSV SJR**, lalu pilih berkas itu.

Data diolah dan disimpan di komputer Anda. Jurnal dicocokkan berdasarkan ISSN; bila ISSN tidak ada, dicocokkan dengan nama jurnal. Ulangi impor setelah SCImago menerbitkan edisi baru, biasanya setahun sekali.

Jika sebuah jurnal tidak ada di data SJR, kemungkinannya:

- jurnal itu tidak terindeks Scopus;
- jurnal baru terindeks dan belum punya kuartil; atau
- ISSN di metadata berbeda dengan ISSN di data SCImago.

Kuartil SJR bisa berbeda dengan kuartil CiteScore di laman Scopus, karena keduanya memakai indikator yang berbeda.

## Peringkat SINTA: dicek ke laman SINTA

SINTA tidak menyediakan API resmi. Bila sakelar **Cek akreditasi SINTA** di Pengaturan menyala, CiteNalar mencari ISSN jurnal di laman publik sinta.kemdiktisaintek.go.id:

- Yang dikirim hanya ISSN.
- Jurnal yang menurut SCImago terbit di luar Indonesia tidak dicek.
- Hasilnya disimpan 30 hari. Jurnal yang tidak ditemukan dicek ulang setelah 7 hari.

Laman SINTA bisa menolak akses dari luar Indonesia atau lewat VPN, dan tampilannya bisa berubah sewaktu-waktu. Bila itu terjadi, statusnya ditampilkan sebagai **tidak bisa dicek**, bukan "tidak terakreditasi", dan tersedia tautan **Cek manual** ke laman SINTA.

Peringkat SINTA berlaku untuk rentang volume tertentu sesuai SK akreditasi. Untuk keperluan resmi (BKD, kenaikan jabatan, syarat kelulusan), cek profil jurnal di SINTA dan sertifikat akreditasinya.
