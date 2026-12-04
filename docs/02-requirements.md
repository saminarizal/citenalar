# 02 — Requirements (Software Requirements Specification)

> Status: Draft Phase 0 · Mengacu IEEE 830 / ISO/IEC/IEEE 29148 secara ringkas.
> Prioritas: **M** = MVP, **P** = Production (v1.x), **R** = Research-only (Lab), **F** = Future.

## 1. Lingkup

CiteNalar = aplikasi desktop (.NET MAUI Blazor Hybrid) + AI Engine lokal (Python/FastAPI) + website statis (Astro). Lihat 04 untuk arsitektur.

## 2. Functional Requirements

### FR-SRCH — Academic Search
| ID | Requirement | Prio |
|---|---|---|
| FR-SRCH-01 | Pencarian single-source dan multi-source paralel | M |
| FR-SRCH-02 | Parameter: keywords, title, author, DOI, PMID, year range, exact phrase, excluded keywords, journal/ISSN, max results/provider, sort | M |
| FR-SRCH-03 | Parameter lanjutan: Scopus EID, OpenAlex ID, S2 Paper ID, document type, field, language, OA status, min citations | P |
| FR-SRCH-04 | Operator AND/OR/NOT, field search; query translator per provider | M (subset), P (lengkap) |
| FR-SRCH-05 | Validasi capability provider sebelum mengirim query; parameter tak didukung ditandai, bukan diam-diam dibuang | M |
| FR-SRCH-06 | Cancellation, progress per provider, partial results, lanjut bila satu provider gagal | M |
| FR-SRCH-07 | Search history: save, rename, duplicate, delete, re-run, export/import konfigurasi | M (save/re-run/delete), P (lainnya) |
| FR-SRCH-08 | Result snapshot & compare | P |

### FR-RES — Search Results
| ID | Requirement | Prio |
|---|---|---|
| FR-RES-01 | MudDataGrid dengan kolom inti (title, authors, year, venue, DOI, citations + sumber, OA, source, retrieval timestamp, metadata status) | M |
| FR-RES-02 | Sort, filter, paging, column chooser, search-within | M |
| FR-RES-03 | Dedup (DOI → ID provider → normalized title+author+year) dengan provenance per field | M |
| FR-RES-04 | Citation count **tidak dijumlahkan**; tampilkan per provider + timestamp | M |
| FR-RES-05 | Aksi: detail, buka URL penerbit, import ke workspace, kirim ke verifikasi/analytics, export terpilih | M |

### FR-PROV — Providers
| ID | Requirement | Prio |
|---|---|---|
| FR-PROV-01 | Crossref (REST, polite pool via `mailto`) | M |
| FR-PROV-02 | OpenAlex (API key wajib sejak 13 Feb 2026) | M |
| FR-PROV-03 | PubMed E-utilities (+ PMC OA untuk full-text legal) | M (PubMed), P (PMC) |
| FR-PROV-04 | Semantic Scholar Graph API (API key opsional) | M |
| FR-PROV-05 | Scopus (Elsevier API; level akses tergantung entitlement — ditentukan via Test Connection dari jaringan kampus) | M (Should) |
| FR-PROV-06 | Google Scholar & GS Profile: **Manual Import Only** (BibTeX/RIS/PoP export) + browser-assisted (buka URL pencarian di browser pengguna) | M |
| FR-PROV-07 | Lens.org & Web of Science: interface extension saja | F |
| FR-PROV-08 | Capability matrix & status provider (Available, Connected, Not Configured, Auth Required, Rate Limited, Subscription Required, Unavailable, Manual Import Only) | M |
| FR-PROV-09 | Test Connection per provider | M |

### FR-WS — Workspace & Documents
| ID | Requirement | Prio |
|---|---|---|
| FR-WS-01 | CRUD + archive project; title, description, keywords, RQs, notes | M |
| FR-WS-02 | Import dokumen PDF, DOCX, TXT, MD (drag & drop) | M |
| FR-WS-03 | Import BibTeX, RIS, CSV, JSON | M |
| FR-WS-04 | Import Excel, EndNote XML, PoP/Scopus/Zotero/Mendeley export | P |
| FR-WS-05 | Preview dokumen, indexing, pencarian dalam dokumen | P |

### FR-VER — Citation Verification & HCV-RAG
| ID | Requirement | Prio |
|---|---|---|
| FR-VER-01 | Parsing dokumen, segmentasi kalimat, ekstraksi in-text citation & bibliografi | M |
| FR-VER-02 | Mapping citation → reference; deteksi mismatch & duplikat | M |
| FR-VER-03 | Ekstraksi klaim (kalimat bersitasi = klaim kandidat) | M |
| FR-VER-04 | Metadata verification multi-sumber (DOI, title, author, year, venue) dengan skor kecocokan per field | M |
| FR-VER-05 | Semantic similarity (Sentence-Transformers) — **bukan** bukti kebenaran | M |
| FR-VER-06 | Hybrid evidence retrieval (BM25 + FAISS + RRF) dari abstrak/full-text legal/dokumen pengguna | M |
| FR-VER-07 | NLI (entailment/neutral/contradiction) | M |
| FR-VER-08 | Decision engine dengan threshold dari validation set + abstention | M |
| FR-VER-09 | Status final: Supported, Unsupported, Contradictory, Invalid Metadata, Irrelevant Citation, Suspected Fabricated Citation, Unverified, Insufficient Evidence | M |
| FR-VER-10 | Explanation template-based deterministik | M |
| FR-VER-11 | Explanation RAG generatif via LLM lokal (opsional) | P/R |
| FR-VER-12 | "Suspected Fabricated" hanya bila ≥2 indikator independen (lihat 14 §6) | M |

### FR-REP — Reports & Export
| ID | Requirement | Prio |
|---|---|---|
| FR-REP-01 | Laporan verifikasi PDF + CSV/JSON | M |
| FR-REP-02 | Export BibTeX, RIS, CSV, JSON | M |
| FR-REP-03 | Excel, EndNote XML; export khusus SLR/PRISMA/dataset | P |

### FR-ANL — Bibliometrics
| ID | Requirement | Prio |
|---|---|---|
| FR-ANL-01 | Total pubs, total citations, cites/paper, cites/year, h, g, i10 — **dengan label "berdasarkan result set ini"** | M |
| FR-ANL-02 | Distribusi tahun, venue, sumber; most cited | M |
| FR-ANL-03 | Topic distribution, author productivity, citation network | P |

### FR-LAB — Experiment Lab
| ID | Requirement | Prio |
|---|---|---|
| FR-LAB-01 | Dataset registry + versioning, run experiment dengan seed & config tersimpan | R (MVP-research) |
| FR-LAB-02 | Baseline M1, M2, M3, M6, M7 | R |
| FR-LAB-03 | Baseline M4 (LLM only), M5 (RAG only) | R (tergantung D7) |
| FR-LAB-04 | Metrik: accuracy, P/R, macro/weighted F1, confusion matrix, FPR/FNR, P@K, R@K, MRR, latency, CPU/RAM, coverage/abstention, calibration (ECE) | R |
| FR-LAB-05 | Ablation & provider ablation | R |

### FR-SYS — Sistem
| ID | Requirement | Prio |
|---|---|---|
| FR-SYS-01 | AI Model Management: download, checksum, versi, lisensi, hapus, deteksi hardware | M (download/checksum/hapus), P (lainnya) |
| FR-SYS-02 | Academic API Settings dengan secure storage | M |
| FR-SYS-03 | Update check via GitHub Releases + verifikasi SHA-256 & signature | P |
| FR-SYS-04 | Activity/audit log tanpa credential | M |
| FR-SYS-05 | Bilingual ID/EN | M |
| FR-SYS-06 | Light/Dark mode | M |
| FR-SYS-07 | Offline: buka app, data lokal tersedia; pencarian baru dinonaktifkan dengan pesan jelas | M |
| FR-SYS-08 | Panel "Data yang dikirim ke layanan eksternal" (query/metadata per request) | M |

### FR-WEB — Website
| ID | Requirement | Prio |
|---|---|---|
| FR-WEB-01 | Halaman sesuai sitemap (lihat 11) bilingual, light/dark | P (Phase 8) |
| FR-WEB-02 | Download center membaca GitHub Releases API saat build; tidak menampilkan installer yang belum ada | P |
| FR-WEB-03 | SHA-256 per aset dipublikasikan | P |

## 3. Non-Functional Requirements

| ID | Kategori | Requirement | Target awal (divalidasi benchmark) |
|---|---|---|---|
| NFR-01 | Privasi | Dokumen pengguna tidak dikirim keluar tanpa persetujuan eksplisit per aksi | 0 upload tanpa consent |
| NFR-02 | Privasi | Hanya metadata/query yang dikirim ke provider; ditampilkan di panel transparansi | 100% request tercatat |
| NFR-03 | Keamanan | FastAPI bind `127.0.0.1` saja + token sesi acak | Tidak ada listener non-loopback |
| NFR-04 | Keamanan | API key di OS secure storage (Windows: DPAPI/Credential Locker via `SecureStorage`; macOS: Keychain) | Tidak ada key di DB/log |
| NFR-05 | Kinerja | Startup app (tanpa AI Engine) | ≤ 5 s pada 8 GB RAM |
| NFR-06 | Kinerja | AI Engine siap (model base dimuat) | ≤ 30 s CPU |
| NFR-07 | Kinerja | Verifikasi 50 referensi (metadata + NLI abstrak, CPU) | ≤ 10 menit (target, diukur) |
| NFR-08 | Reliabilitas | Kegagalan 1 provider tidak menggagalkan pencarian | Partial result selalu tampil |
| NFR-09 | Kepatuhan | Patuh rate limit resmi setiap provider (token bucket per provider) | 0 pelanggaran terdeteksi (429 ditangani) |
| NFR-10 | Reproducibility | Setiap run menyimpan query, translated query, versi model, threshold, seed, timestamp | 100% run |
| NFR-11 | Maintainability | Clean Architecture + SOLID; coverage unit test domain/application | ≥ 70% (target) |
| NFR-12 | Aksesibilitas | Keyboard navigation, kontras WCAG 2.1 AA | Lulus audit a11y |
| NFR-13 | Portabilitas | Windows 10 1809+/11 x64; macOS (Mac Catalyst min 15.0 per .NET 10) Apple Silicon | Build + uji manual per rilis |
| NFR-14 | Ukuran | Installer utama tanpa model; model diunduh terpisah | Installer < 500 MB (target, tergantung runtime Python) |
| NFR-15 | i18n | Semua string UI di resource file ID/EN | 100% |

## 4. Constraints

- Tanpa 9Router / AI gateway pihak ketiga; tanpa server AI pusat; tanpa akun CiteNalar wajib.
- Verifikasi utama tidak bergantung pada LLM berbayar.
- Google Scholar: tanpa scraping otomatis (robots.txt men-disallow `/scholar`).
- Data provider tunduk lisensi masing-masing (mis. SciFact CC BY-NC 2.0; OpenAlex CC0; Scopus non-commercial).

## 5. Acceptance Criteria (contoh pola)

Setiap fitur memakai format Given/When/Then di 21-product-backlog.md. Contoh:

> **FR-RES-04** Given publikasi yang sama ditemukan di Crossref (cited-by 120) dan OpenAlex (cited-by 134), When hasil ditampilkan, Then kolom citation menampilkan kedua nilai dengan label sumber dan tanggal pengambilan, dan tidak ada nilai 254.

## 6. Asumsi

- A1: Pengguna memiliki koneksi internet untuk pencarian; verifikasi atas cache bisa offline.
- A2: Pengguna dapat mendaftar API key gratis (OpenAlex, NCBI, S2, Elsevier) sendiri.
- A3: Bahasa dokumen utama: Inggris; dukungan Indonesia untuk UI. Klaim berbahasa Indonesia terhadap sumber berbahasa Inggris = kasus cross-lingual (lihat 14 §8).
