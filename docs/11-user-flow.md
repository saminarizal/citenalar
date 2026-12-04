# 11 — Sitemap & User Flow

## 1. Sitemap Website (citenalar.org)

```
/                     Home (landing 17 section)
├── /features
├── /how-it-works
├── /download         Download Center (GitHub Releases)
├── /installation     Installation Guide (Windows, macOS; unsigned guidance bila berlaku)
├── /system-requirements
├── /docs             Dokumentasi pengguna (MDX)
│   └── /docs/api-configuration   (cara mendapatkan API key tiap provider)
├── /academic-sources Kategori sumber vs status akses aktual
├── /research         HCV-RAG framework, publikasi, dataset card
├── /changelog
├── /faq
├── /privacy
├── /license
├── /about
└── /contact          (tautan GitHub Issues / email; tanpa form yang mengumpulkan data)
/en/...               Versi bahasa Inggris (default locale: ID atau EN → keputusan konten)
```

## 2. Sitemap Desktop
Lihat 09 §3.

## 3. User Flows

### UF-01 First run
```mermaid
flowchart TD
  A[Install & buka CiteNalar] --> B{Runtime AI terpasang?}
  B -- tidak --> C[Dialog: unduh runtime AI + model dasar<br/>ukuran, lisensi, checksum]
  C --> D[Unduh & verifikasi SHA-256/signature]
  B -- ya --> E[Pilih bahasa & tema]
  D --> E --> F[Opsional: isi email kontak & API key<br/>OpenAlex/NCBI/S2/Elsevier]
  F --> G[Test Connection]
  G --> H[Dashboard kosong + CTA]
```

### UF-02 Pencarian multi-sumber
```mermaid
flowchart LR
  S[Isi query] --> P[Pilih provider] --> V{Capability OK?}
  V -- parameter tidak didukung --> W[Peringatan per provider] --> T
  V -- ok --> T[Preview translated query] --> R[Run paralel]
  R --> X{Provider gagal?}
  X -- ya --> Y[Banner partial + status] --> N
  X -- tidak --> N[Normalisasi + dedup] --> G[Grid hasil]
  G --> I[Import ke workspace / Kirim ke verifikasi / Export / Simpan pencarian]
```

### UF-03 Verifikasi dokumen
```mermaid
flowchart TD
  U[Upload PDF/DOCX] --> P[Parse lokal]
  P --> E[Tinjau ekstraksi: klaim, sitasi, referensi, mapping]
  E --> C[Konfigurasi: provider, scope evidence, model, explanation mode]
  C --> K{Butuh kirim full-text ke luar?}
  K -- ya --> D[Consent dialog per aksi] --> J
  K -- tidak --> J[Jalankan job]
  J --> M[Metadata verification multi-source]
  M --> R[Ambil evidence: abstrak/OA full-text/dokumen pengguna]
  R --> N[Hybrid retrieval + NLI + decision engine]
  N --> O[Hasil per sitasi + Evidence Explorer]
  O --> X[Export laporan PDF/CSV/JSON]
```

### UF-04 Import Google Scholar (manual)
Buka di Google Scholar (browser pengguna) → pengguna ekspor BibTeX/EndNote atau file PoP → Import → mapping kolom → normalisasi → tersedia di workspace (provider = `gscholar`, access_mode = manual_import).

### UF-05 Offline
App dibuka tanpa internet → banner offline → pencarian baru & metadata verification online dinonaktifkan → verifikasi tetap bisa memakai cache + dokumen lokal, hasil diberi status `unverified` bila metadata tak tersedia, dengan catatan keterbatasan.

### UF-06 Eksperimen Lab
Pilih dataset & split → pilih model (M1–M7/ablation) → konfigurasi threshold/seed → run → metrik + confusion matrix → bandingkan run → export CSV/LaTeX tabel.

### UF-07 Update
Check update → bandingkan versi → tampilkan release notes → unduh → verifikasi SHA-256 + signature → backup DB → jalankan installer → migrasi → cek kompatibilitas model.
