---
title: Memulai
description: Dari instalasi sampai verifikasi pertama dalam beberapa langkah.
order: 1
---

1. **Pasang CiteNalar** sesuai [panduan instalasi](/installation/). Pilih tipe *Lengkap* bila Anda ingin penilaian dukungan klaim.
2. **Buka aplikasi.** Dashboard menampilkan status AI Engine. Tunggu sampai statusnya berjalan.
3. **Unduh model** di menu **Model AI**: model embedding (±91 MB) dan model NLI (±740 MB). Setelah unduhan selesai, jalankan **Periksa integritas**.
4. **Atur sumber akademik** di menu **API Akademik**. Isi email kontak dan API key yang Anda punya, lalu tekan **Test Connection** untuk tiap sumber. Lihat [Konfigurasi API](/docs/api-configuration/).
5. **Buat proyek** di menu **Proyek**, lalu **impor naskah** (PDF, DOCX, TXT, atau Markdown) di menu **Verifikasi sitasi**.
6. **Verifikasi sitasi** dari menu **Verifikasi sitasi**. Lihat [Memverifikasi sitasi](/docs/verifying-citations/).

## Di mana data saya?

Semua data disimpan di komputer Anda:

- Windows: `%LOCALAPPDATA%\CiteNalar`
- macOS: `~/Library/CiteNalar`

Folder ini berisi database proyek, dokumen yang diimpor, model, laporan ekspor, dan cache hasil pencarian. API key tidak ada di folder ini; key disimpan di penyimpanan rahasia sistem operasi.
