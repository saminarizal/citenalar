# Security Policy

## Melaporkan kerentanan
Jangan membuka issue publik untuk kerentanan. Gunakan **GitHub Security Advisories** (tab *Security → Report a vulnerability*) pada repositori ini. Kami menanggapi dalam 7 hari.

## Versi yang didukung
Belum ada rilis publik. Kebijakan ini berlaku untuk branch `main`.

## Prinsip keamanan CiteNalar
- API key penyedia akademik disimpan di secure storage OS (Windows Credential Locker / macOS Keychain), **bukan** di database, file konfigurasi, atau log.
- AI Engine hanya mendengarkan `127.0.0.1` dan menolak request tanpa token sesi.
- Dokumen pengguna tidak dikirim ke layanan eksternal tanpa persetujuan per aksi.
- Model hanya dimuat dari format `safetensors` dengan checksum terverifikasi.
- Pembaruan aplikasi hanya dijalankan setelah verifikasi SHA-256 dan tanda tangan.

Rincian: [docs/12-security-architecture.md](docs/12-security-architecture.md).

## Untuk kontributor
- Jangan pernah meng-commit key, token, sertifikat, atau `.env`. Gunakan `.env.example` sebagai template.
- Jika secret tidak sengaja ter-commit: **cabut/rotasi segera** di penyedia, lalu bersihkan riwayat.
