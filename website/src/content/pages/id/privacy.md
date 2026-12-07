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
- Saat mengecek retraksi: DOI publikasi, ke Crossref.
- Saat mencari rekomendasi sitasi: kata kunci yang dibentuk dari klaim, atau kueri yang Anda tulis sendiri.
- Email kontak, bila Anda mengisinya, ke Crossref dan PubMed/NCBI sesuai pedoman mereka.
- API key Anda, hanya ke penyedia pemilik key tersebut.

**Dikirim ke Zotero, hanya bila Anda menghubungkannya:** API key Zotero Anda, dan metadata publikasi (judul, penulis, tahun, venue, DOI, abstrak) yang Anda pilih untuk dikirim. Impor dari Zotero hanya membaca pustaka Anda.

**Parafrase berjejak (eksperimen):** memakai Ollama yang Anda pasang sendiri di komputer ini. CiteNalar hanya mau terhubung ke alamat lokal (127.0.0.1/localhost), jadi kalimat sumber dan hasilnya tidak dikirim ke layanan AI luar.

Ketentuan dan kebijakan privasi setiap sumber berlaku. Tautan ke dokumentasi resminya ada di [Sumber akademik](/academic-sources/).

**Tidak ada:**

- akun, login, atau server CiteNalar,
- telemetri, analitik, atau laporan crash otomatis,
- unggahan dokumen ke layanan AI pihak ketiga.

API key disimpan terenkripsi oleh sistem operasi (DPAPI di Windows, Keychain di macOS). Key tidak ditulis ke database, berkas konfigurasi, atau log. AI Engine hanya menerima koneksi dari komputer Anda sendiri (127.0.0.1) dengan token sesi acak.

Model AI diunduh dari Hugging Face hanya saat Anda memintanya. Komponen AI lokal (PyTorch dan Transformers) diunduh dari halaman rilis CiteNalar di GitHub hanya saat Anda menekan **Unduh komponen AI**. Permintaan itu tidak membawa data Anda; GitHub hanya melihat alamat IP dan berkas yang diminta.

## Website ini

- Situs statis tanpa cookie, tanpa analitik, dan tanpa skrip pihak ketiga. Font disajikan dari situs ini sendiri.
- Satu-satunya data yang disimpan di browser Anda adalah pilihan tema terang/gelap (`localStorage`).
- Website tidak memproses dokumen apa pun.
- Halaman Unduh dibangun dari data publik GitHub Releases. Saat Anda mengunduh, berkas diambil langsung dari GitHub, dan kebijakan privasi GitHub berlaku.

## Kontak

Pertanyaan tentang privasi dapat diajukan lewat [GitHub Issues](https://github.com/saminarizal/citenalar/issues).
