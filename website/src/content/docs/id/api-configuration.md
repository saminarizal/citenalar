---
title: Konfigurasi API
description: Email kontak dan API key untuk tiap sumber akademik, dan di mana mendapatkannya.
order: 5
---

Semua pengaturan ada di menu **API Akademik**. Key disimpan terenkripsi oleh sistem operasi dan hanya dikirim ke penyedianya sendiri. Untuk menghapus key, kosongkan isiannya lalu tekan **Simpan**.

## Email kontak

Dianjurkan. Email dikirim ke Crossref (parameter `mailto`, agar masuk *polite pool* yang lebih stabil) dan ke NCBI/PubMed (parameter `email`), sesuai pedoman kedua penyedia itu.

## Per sumber

| Sumber | Perlu key? | Cara mendapatkan |
|---|---|---|
| Crossref | Tidak | Cukup isi email kontak. [Dokumentasi akses Crossref](https://crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/) |
| OpenAlex | Ya (gratis, kuota harian) | Ikuti [panduan autentikasi OpenAlex](https://help.openalex.org/api/authentication/). |
| Semantic Scholar | Opsional | Ajukan key di [halaman API Semantic Scholar](https://www.semanticscholar.org/product/api). Tanpa key, Anda memakai kuota bersama yang sering penuh. Dengan key, batasnya 1 permintaan per detik. |
| PubMed | Opsional | API key NCBI menaikkan batas permintaan; caranya ada di [dokumentasi E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25497/). |
| Scopus | Ya | Buat key di [Elsevier Developer Portal](https://dev.elsevier.com/api_key_settings.html). Data lengkap membutuhkan langganan institusi: akses dari jaringan kampus, atau *institutional token* bila institusi Anda memberikannya. |
| Google Scholar | — | Tidak ada API resmi. Tanpa SerpApi, CiteNalar hanya membuka pencarian di browser Anda. |
| Google Scholar (via SerpApi) | Ya, opsional (berkuota) | Daftar di [SerpApi](https://serpapi.com/users/sign_up), lalu salin kunci dari dashboard akun. Lihat bagian di bawah. |

Setelah menyimpan, tekan **Test Connection**. Hasilnya menunjukkan apakah sumber tersedia, apakah key diterima, dan pesan dari penyedia bila ada masalah (misalnya kuota habis atau langganan dibutuhkan).

## Google Scholar lewat SerpApi

Google tidak menyediakan API resmi untuk Google Scholar, dan CiteNalar sendiri tidak pernah mengambil halaman Google Scholar secara otomatis. Bila Anda ingin hasil Google Scholar langsung masuk ke **Pencarian** tanpa mengimpor berkas, Anda bisa memakai **SerpApi**, layanan pihak ketiga yang mengambil hasil Google Scholar untuk Anda dan mengirimkannya sebagai data.

- **Pilihan Anda sendiri.** SerpApi memakai akun dan kunci Anda. Kata kunci pencarian dikirim ke SerpApi, dan pemakaiannya tunduk pada ketentuan akun SerpApi Anda.
- **Kuota.** Paket gratis SerpApi memberi 250 pencarian per bulan. Setiap 20 hasil memakai 1 pencarian, dan CiteNalar membatasi satu kueri paling banyak 100 hasil (5 pencarian). **Test Connection** memakai Account API SerpApi, yang tidak mengurangi kuota, dan menampilkan sisa pencarian Anda.
- **Tidak dicentang otomatis.** Walaupun kuncinya sudah tersimpan, sumber ini harus Anda centang sendiri di Pencarian, supaya kuota tidak terpakai tanpa sengaja.
- **Sintaks.** Kata kunci, `"frasa"`, `OR`, `-kata`, judul, penulis, nama jurnal, dan rentang tahun diterjemahkan ke sintaks Google Scholar. Filter ISSN tidak didukung. DOI dicari sebagai kata kunci.
- **Batas data.**
  - Cuplikan teks dari Google **bukan abstrak**, jadi tidak disimpan dan tidak pernah dipakai sebagai bukti verifikasi.
  - Google Scholar sering memotong nama penulis dan jurnal ("…"); hasil yang terpotong diberi catatan.
  - DOI hanya ada bila tampak di tautan hasil.
  - Jumlah sitasi ditampilkan sebagai "Google Scholar (via SerpApi)" beserta tanggal pengambilannya, dan tidak dijumlahkan dengan sumber lain.

## Kuota

Setiap penyedia punya batas permintaan sendiri. CiteNalar membatasi laju permintaan per sumber dan menyimpan hasil di cache 7 hari agar kuota tidak cepat habis. Bila sebuah sumber kehabisan kuota, sumber lain tetap dipakai dan statusnya ditampilkan.
