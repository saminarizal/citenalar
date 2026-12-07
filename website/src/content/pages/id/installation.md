---
title: Panduan instalasi
description: Memasang, menjalankan pertama kali, dan menghapus CiteNalar di Windows dan macOS.
---

> Installer CiteNalar **belum ditandatangani secara digital**. Windows dan macOS akan memperingatkan saat Anda membukanya. Langkah di bawah menjelaskan cara melanjutkan dengan aman: selalu cocokkan SHA-256 berkas dengan nilai di halaman Unduh.

## Windows

1. Unduh `CiteNalar-win-x64.exe` dari [halaman Unduh](/download/).
2. Periksa checksum di PowerShell: `Get-FileHash .\CiteNalar-win-x64.exe -Algorithm SHA256`. Hasilnya harus sama dengan nilai SHA-256 di halaman Unduh.
3. Jalankan installer. Bila muncul "Windows protected your PC", pilih **More info**, lalu **Run anyway**.
4. CiteNalar terpasang untuk pengguna Anda saja, di `%LOCALAPPDATA%\Programs\CiteNalar`, tanpa hak administrator.

## macOS

1. Unduh `CiteNalar-macos-arm64.dmg` dari [halaman Unduh](/download/).
2. Periksa checksum di Terminal: `shasum -a 256 CiteNalar-macos-arm64.dmg`.
3. Buka DMG, lalu seret **CiteNalar** ke **Applications**.
4. Buka CiteNalar dengan klik kanan, pilih **Open**, lalu **Open** sekali lagi. Bila tetap diblokir, buka **System Settings → Privacy & Security** dan pilih **Open Anyway**.

## Komponen AI lokal

Sejak 0.1.7 installer standar tidak membawa komponen AI lokal (PyTorch dan Transformers) supaya unduhan awalnya kecil. Komponen ini dibutuhkan untuk penilaian isi klaim (M7) dan Buat paragraf. Ada tiga cara memasangnya:

- **Dari aplikasi** (disarankan): buka **Model AI**, lalu tekan **Unduh komponen AI**. Berkas diambil dari halaman rilis CiteNalar di GitHub dan diperiksa dengan sidik jari SHA-256 yang tertanam di aplikasi sebelum dipasang.
- **Installer offline**: `CiteNalar-win-x64-offline.exe` atau `CiteNalar-macos-arm64-offline.dmg` sudah membawa komponen AI. Pilih ini bila komputer tidak terhubung ke internet setelah dipasang. Di Windows, installer offline menawarkan tipe **Lengkap** (dengan komponen AI) atau **Ringkas** (verifikasi metadata saja).
- **Impor berkas**: unduh `CiteNalar-ml-win-x64.tar.br` atau `CiteNalar-ml-macos-arm64.tar.br` dari halaman Unduh di komputer lain, lalu di **Model AI** pilih **Impor berkas**.

Tanpa komponen AI, verifikasi tetap berjalan dengan metode metadata (M1).

## Pertama kali dijalankan

1. Dashboard menunjukkan status AI Engine. Engine dijalankan otomatis oleh aplikasi.
2. Buka **Model AI**. Pasang komponen AI lokal bila belum ada (lihat di atas), lalu unduh model embedding serta NLI. Integritas model diperiksa setelah diunduh.
3. Buka **API Akademik**. Isi email kontak (dikirim ke Crossref dan PubMed/NCBI sesuai pedoman mereka) dan API key yang Anda punya. Lihat [konfigurasi API](/docs/api-configuration/).
4. Buat proyek, impor naskah, lalu jalankan verifikasi. Lihat [Memverifikasi sitasi](/docs/verifying-citations/).

## Menghapus

- **Windows:** Settings → Apps → CiteNalar → Uninstall.
- **macOS:** pindahkan CiteNalar dari Applications ke Trash.

Data proyek, riwayat, dan model **tidak** ikut terhapus. Hapus foldernya secara manual bila Anda ingin membersihkannya:

- Windows: `%LOCALAPPDATA%\CiteNalar`
- macOS: `~/Library/CiteNalar`

API key tersimpan di penyimpanan rahasia sistem operasi. Hapus lebih dulu dari layar **API Akademik** sebelum uninstall.
