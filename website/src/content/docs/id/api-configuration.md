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
| Google Scholar | — | Tidak ada API resmi. CiteNalar hanya membuka pencarian di browser. |

Setelah menyimpan, tekan **Test Connection**. Hasilnya menunjukkan apakah sumber tersedia, apakah key diterima, dan pesan dari penyedia bila ada masalah (misalnya kuota habis atau langganan dibutuhkan).

## Kuota

Setiap penyedia punya batas permintaan sendiri. CiteNalar membatasi laju permintaan per sumber dan menyimpan hasil di cache 7 hari agar kuota tidak cepat habis. Bila sebuah sumber kehabisan kuota, sumber lain tetap dipakai dan statusnya ditampilkan.
