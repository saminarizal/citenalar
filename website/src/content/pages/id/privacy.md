---
title: Privasi
description: Data apa yang tetap di komputer Anda, apa yang dikirim ke sumber akademik, dan apa yang dilakukan website ini.
---

## Aplikasi CiteNalar

**Tetap di komputer Anda:**

- Naskah dan dokumen yang Anda impor, beserta seluruh teksnya.
- Klaim, hasil verifikasi, bukti, laporan, proyek, dan riwayat.
- Model AI dan semua pemrosesannya.

**Dikirim ke sumber akademik yang Anda pilih:**

- Saat mencari: kueri dan filter Anda.
- Saat memverifikasi: DOI, judul, nama penulis, dan tahun referensi. Isi naskah dan kalimat klaim tidak dikirim.
- Email kontak, bila Anda mengisinya, ke Crossref dan PubMed/NCBI sesuai pedoman mereka.
- API key Anda, hanya ke penyedia pemilik key tersebut.

Ketentuan dan kebijakan privasi setiap sumber berlaku. Tautan ke dokumentasi resminya ada di [Sumber akademik](/academic-sources/).

**Tidak ada:**

- akun, login, atau server CiteNalar,
- telemetri, analitik, atau laporan crash otomatis,
- unggahan dokumen ke layanan AI pihak ketiga.

API key disimpan terenkripsi oleh sistem operasi (DPAPI di Windows, Keychain di macOS). Key tidak ditulis ke database, berkas konfigurasi, atau log. AI Engine hanya menerima koneksi dari komputer Anda sendiri (127.0.0.1) dengan token sesi acak.

Model AI diunduh dari Hugging Face hanya saat Anda memintanya.

## Website ini

- Situs statis tanpa cookie, tanpa analitik, dan tanpa skrip pihak ketiga. Font disajikan dari situs ini sendiri.
- Satu-satunya data yang disimpan di browser Anda adalah pilihan tema terang/gelap (`localStorage`).
- Website tidak memproses dokumen apa pun.
- Halaman Unduh dibangun dari data publik GitHub Releases. Saat Anda mengunduh, berkas diambil langsung dari GitHub, dan kebijakan privasi GitHub berlaku.

## Kontak

Pertanyaan tentang privasi dapat diajukan lewat [GitHub Issues](https://github.com/saminarizal/citenalar/issues).
