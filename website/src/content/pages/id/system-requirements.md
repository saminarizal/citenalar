---
title: Kebutuhan sistem
description: Perangkat dan sistem operasi yang dibutuhkan CiteNalar, berdasarkan build yang sudah diuji.
---

> Ukuran di bawah adalah perkiraan; ukuran pasti setiap berkas tercantum di halaman Unduh. Kebutuhan RAM dan waktu proses belum diukur di perangkat nyata, jadi masih berupa target.

## Windows

| | Kebutuhan |
|---|---|
| Sistem operasi | Windows 10 versi 1809 (build 17763) atau lebih baru, 64-bit (x64) |
| Komponen tambahan | Microsoft Edge WebView2 Runtime (sudah ada di Windows 11) |
| Prosesor | x64. Windows on ARM belum didukung. |
| GPU | Tidak wajib. Model berjalan di CPU. |

## macOS

| | Kebutuhan |
|---|---|
| Sistem operasi | macOS 14 Sonoma atau lebih baru (komponen AI membutuhkan macOS 14) |
| Prosesor | Apple Silicon (M1 atau lebih baru). Mac berprosesor Intel tidak didukung karena PyTorch tidak lagi merilis versi untuknya. |

## Ruang disk

| Bagian | Ukuran |
|---|---|
| Installer Windows / DMG macOS | ±229 MiB / ±461 MiB |
| AI Engine inti (terpasang) | ±90–110 MiB |
| Komponen AI (PyTorch, Transformers; terpasang) | ±1 GiB |
| Model embedding (all-MiniLM-L6-v2) | ±91 MB, diunduh saat Anda memintanya |
| Model NLI (DeBERTa-v3-base) | ±740 MB, diunduh saat Anda memintanya |

Siapkan minimal 3 GB ruang kosong untuk instalasi lengkap dengan kedua model, ditambah ruang untuk dokumen proyek Anda.

## Memori dan koneksi

- RAM: target 8 GB. Verifikasi metadata saja (M1) jauh lebih ringan daripada HCV-RAG penuh (M7).
- Internet dibutuhkan untuk pencarian, verifikasi metadata, dan mengunduh model. Membuka proyek dan hasil verifikasi yang tersimpan tidak membutuhkan internet.

## Model tambahan (opsional)

Dua model di atas adalah default dan cukup untuk semua fitur. Di menu **Model AI** ada empat model tambahan yang boleh dipakai bila RAM perangkat cukup. CiteNalar memakai paling banyak separuh RAM perangkat; model yang tidak muat diberi tanda **RAM tidak cukup** dan tidak bisa diunduh.

| Model | Fungsi | Unduhan | Memori kerja (terukur) | Perangkat 8 GB |
|---|---|---|---|---|
| DeBERTa-v3-large (NLI) | Menilai isi klaim berbahasa Inggris; sekitar 3 kali lebih lambat | ±880 MB | ±1,3 GB | Bisa |
| mDeBERTa-v3-base multibahasa (NLI) | Menilai isi klaim berbahasa Indonesia | ±580 MB | ±1,0 GB | Bisa |
| multilingual-e5-base (embedding) | Relevansi untuk klaim berbahasa Indonesia | ±1,1 GB | ±1,3 GB | Bisa |
| BGE-M3 (embedding) | Relevansi multibahasa, paling berat | ±2,3 GB | ±2,2 GB | Bisa, tetapi tidak bersamaan dengan model tambahan lain |

Memori kerja diukur di Lab CiteNalar (kenaikan memori setelah model dimuat). Ambang keputusan untuk model tambahan masih sementara.

## Opsional: LLM lokal untuk parafrase berjejak

Eksperimen parafrase berjejak membutuhkan [Ollama](https://ollama.com/download) yang terpasang di komputer yang sama, ditambah satu model (mis. `qwen2.5:3b`, ±2 GB disk). Fitur lain tidak membutuhkannya. Kecepatannya di laptop tanpa GPU belum diukur; panel di menu **Model AI** mengukurnya di perangkat Anda.

## Belum didukung

Linux, Windows on ARM, Mac Intel, dan perangkat seluler.
