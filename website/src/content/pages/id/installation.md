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

Installer sudah lengkap: komponen AI lokal (PyTorch dan Transformers) untuk penilaian isi klaim (M7) dan Buat paragraf ikut terpasang. Tidak ada yang perlu dipilih atau diunduh terpisah. Model AI (NLI dan embedding) tetap diunduh dari menu **Model AI**.


## Pertama kali dijalankan

1. Dashboard menunjukkan status AI Engine. Engine dijalankan otomatis oleh aplikasi.
2. Buka **Model AI** dan unduh model embedding serta NLI. Integritas model diperiksa setelah diunduh.
3. Buka **API Akademik**. Isi email kontak (dikirim ke Crossref dan PubMed/NCBI sesuai pedoman mereka) dan API key yang Anda punya. Lihat [konfigurasi API](/docs/api-configuration/).
4. Buat proyek, impor naskah, lalu jalankan verifikasi. Lihat [Memverifikasi sitasi](/docs/verifying-citations/).

## Menghapus

- **Windows:** Settings → Apps → CiteNalar → Uninstall.
- **macOS:** pindahkan CiteNalar dari Applications ke Trash.

Data proyek, riwayat, dan model **tidak** ikut terhapus. Hapus foldernya secara manual bila Anda ingin membersihkannya:

- Windows: `%LOCALAPPDATA%\CiteNalar`
- macOS: `~/Library/CiteNalar`

API key tersimpan di penyimpanan rahasia sistem operasi. Hapus lebih dulu dari layar **API Akademik** sebelum uninstall.
