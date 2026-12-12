---
title: Peringkat jurnal (Scopus dan SINTA)
description: Cara CiteNalar menampilkan kuartil Scopus Q1–Q4 dan peringkat SINTA 1–6 secara otomatis, dari mana datanya, dan batasannya.
order: 6
---

Di **Pencarian**, **Rekomendasi sitasi**, dan panel detail **Verifikasi**, setiap jurnal bisa diberi label:

- **Scopus Q1–Q4**: kuartil jurnal menurut Scopus, dihitung dari persentil CiteScore jurnal itu di subjek Scopus-nya.
- **Scopus** (tanpa kuartil): jurnal terindeks Scopus, tetapi data persentilnya tidak didapat.
- **SINTA 1–6**: peringkat akreditasi jurnal nasional menurut laman SINTA.

Kedua label juga bisa dipakai untuk menyaring hasil, misalnya hanya Q1–Q2 atau hanya SINTA 1–2. Ada juga pilihan **Tanpa peringkat** untuk jurnal yang tidak punya keduanya. Semuanya berjalan otomatis; tidak ada berkas yang perlu diunduh atau diimpor.

Peringkat menilai **jurnalnya**, bukan kebenaran isi artikel atau kecocokannya dengan klaim Anda. Artikel di jurnal Q1 tetap bisa tidak mendukung klaim.

## Kuartil Scopus: lewat Scopus API

CiteNalar memakai **kunci API Elsevier** yang Anda pasang di menu **API akademik**. Kunci ini gratis untuk penggunaan non-komersial.

- Setiap jurnal dicari berdasarkan ISSN-nya di Scopus Serial Title API, lalu hasilnya disimpan 60 hari.
- Kuartil diambil dari subjek dengan persentil tertinggi: Q1 = persentil 75–99, Q2 = 50–74, Q3 = 25–49, Q4 = 0–24.
- Nilai CiteScore ditautkan ke halaman jurnal di Scopus.

Ada tiga hal yang perlu diketahui:

- Kuartil ini adalah **kuartil CiteScore** yang ditampilkan Scopus sendiri. Hasilnya bisa berbeda dengan **kuartil SJR** dari SCImago. Bila kampus Anda mensyaratkan kuartil SJR, cek juga di scimagojr.com.
- Sebagian kunci API, terutama yang dipakai di luar jaringan kampus pelanggan Scopus, tidak mendapat data persentil CiteScore. Dalam keadaan itu jurnal tetap ditandai **Scopus** (terindeks), tetapi tanpa kuartil.
- Kuota kunci API Elsevier dihitung per minggu. CiteNalar mengecek setiap jurnal sekali dan menyimpan hasilnya, sehingga pemakaian kuotanya kecil.

CiteNalar tidak mengambil data dari SCImago, karena SCImago melarang pengunduhan otomatis datanya dan lamannya memblokir aplikasi non-peramban.

## Peringkat SINTA: dicek ke laman SINTA

SINTA tidak menyediakan API resmi. Bila sakelar **Cek akreditasi SINTA** di **Pengaturan › Peringkat jurnal** menyala, CiteNalar mencari ISSN jurnal di laman publik sinta.kemdiktisaintek.go.id:

- Yang dikirim hanya ISSN.
- Jurnal yang menurut OpenAlex terbit di luar Indonesia tidak dicek.
- Hasilnya disimpan 30 hari. Jurnal yang tidak ditemukan dicek ulang setelah 7 hari.

Laman SINTA bisa menolak akses dari luar Indonesia atau lewat VPN, dan tampilannya bisa berubah sewaktu-waktu. Bila itu terjadi, statusnya ditampilkan sebagai **tidak bisa dicek**, bukan "tidak terakreditasi", dan tersedia tautan **Cek manual** ke laman SINTA.

Peringkat SINTA berlaku untuk rentang volume tertentu sesuai SK akreditasi. Untuk keperluan resmi (BKD, kenaikan jabatan, syarat kelulusan), cek profil jurnal di SINTA dan sertifikat akreditasinya.
