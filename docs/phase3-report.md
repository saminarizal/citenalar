# CiteNalar — Laporan Phase 3 (Unified Search)

> Tanggal: 2026-12-05 · Commit: `b8a1928` (engine), `5deeec5` (desktop), `1e1348a` (lock file) · Repo: https://github.com/saminarizal/citenalar
> Status: **Pencarian terpadu selesai dan hijau di CI pada 3 OS.** Live test lintas sumber (Crossref + PubMed) lulus. Halaman baru belum diuji interaktif di perangkat nyata.

## 1. Completed Tasks
| Item | Hasil |
|---|---|
| **Query translator** (CN-020): sintaks boolean pengguna (`AND/OR/NOT`, `"frasa"`, `-kata`, `title:`, `author:`, kurung) → AST → sintaks asli 5 provider. Field baru: PMID, frasa eksak, pengecualian, jurnal, ISSN | ✅ 28 test |
| Degradasi semantik selalu dicatat sebagai peringatan; yang tak bisa dikirim ke provider diterapkan sebagai **filter pasca-ambil** dan jumlah yang dibuang dilaporkan; query yang tak bisa diekspresikan → provider **dilewati dengan alasan**, bukan hasil kosong (FR-SRCH-05) | ✅ |
| **Orkestrator** (CN-021): fan-out paralel, status per sumber (`completed/failed/timed_out/skipped/cancelled`), batas waktu per sumber, pembatalan, hasil parsial tetap didedup | ✅ |
| **Deduplikasi** (CN-022/023): DOI → identifier provider → judul+tahun+penulis pertama; **tidak pernah menggabungkan DOI berbeda**; judul identik di klaster berbeda ditandai "kemungkinan duplikat"; provenance per field; konflik nilai antar-sumber dicatat | ✅ 10 test |
| Relevansi gabungan: Reciprocal Rank Fusion (k=60) atas peringkat provider, diberi label sebagai kesepakatan peringkat, bukan kebenaran | ✅ |
| **Cache** engine.db (TTL 7 hari): kunci = terjemahan query + jumlah maks + tingkat akses (tanpa nilai secret); hasil cache menampilkan waktu pengambilan aslinya | ✅ |
| **Bibliometrik** (FR-ANL-01/02): h, g, i10, sitasi/publikasi, sitasi/tahun, distribusi tahun/venue/sumber, paling banyak disitasi — dari **satu** provider sitasi yang dipilih, dengan catatan cakupan | ✅ |
| API: `/v1/search/translate`, `/v1/search` (202), `/v1/search/{id}`, `/results` (paging + urutan), `DELETE /v1/jobs/{id}`, `/v1/bibliometrics`, `/v1/cache/stats`, `DELETE /v1/cache` | ✅ |
| **Riwayat pencarian** (CN-025) di app.db: setiap run dicatat dengan status per sumber; permintaan identik = satu entri; ganti nama, jalankan ulang, hapus (cascade) | ✅ |
| Skema app.db sebagai migrasi SQL berversi (`schema_version`) | ✅ |
| Halaman **Pencarian** (menggantikan pratinjau Phase 2) dan **Riwayat** + statistik/kosongkan cache | ✅ build Windows & macOS |
| K5: logging engine via LoggerMessage · K7: `packages.lock.json` + locked restore di CI | ✅ |

## 2. Test Results (bukti CI)
| Suite | Ubuntu | Windows | macOS arm64 |
|---|---|---|---|
| Engine pytest — 109 test saat rilis Phase 3, 110 setelah perbaikan pesan S2 (ruff + mypy strict bersih) | ✅ | ✅ | ✅ |
| .NET — 26 test, termasuk `SearchIntegrationTests` (.NET ↔ engine nyata) dan `SearchHistoryTests` | ✅ | ✅ | ✅ |
| Restore NuGet dalam locked mode | ✅ | ✅ | ✅ |
| Build MAUI (publish win-x64 / Mac Catalyst) | — | ✅ | ✅ |

**Live (run `47458388473`, 2026-12-05):** Crossref ✅, PubMed ✅, **unified Crossref + PubMed ✅** — DOI 10.1038/nature14539 dari kedua sumber menjadi satu klaster dengan PMID 26017442, dan jumlah sitasi hanya dari Crossref (PubMed tidak menyediakannya). OpenAlex, Scopus: *skip* (secret belum ada). Semantic Scholar: *skip* (pool anonim 429). Test yang sama juga lulus dari workspace pengembangan.

**Live setelah secret OpenAlex & Elsevier diisi (run `47463697056` dan `47463916046`, 2026-12-05):** OpenAlex ✅ (termasuk boolean di `search`, filter `pmid:`, `title.search` + `primary_location.source.issn`), Scopus ✅ dari runner CI tanpa insttoken (koneksi, lookup DOI, boolean `AND NOT`, `PMID()`), Crossref ✅, PubMed ✅, unified ✅. Semantic Scholar ❌: secret `S2_API_KEY` terisi (44 karakter, tanpa spasi di tepi), tetapi diagnostik run `47464494330` menunjukkan permintaan **pertama** dengan key sudah 429, dan probe dengan key maupun tanpa key mendapat jawaban identik (`TooManyRequestsException` dari API Gateway, pesan "apply for a key"). Artinya key tidak memberi kuota tersendiri — kemungkinan belum aktif atau bukan API key yang disetujui. Kode CiteNalar tidak diubah untuk ini; pesan error kini menyarankan pengecekan key.

**Penyelesaian (run manual `47465701166`, 2026-12-05 09.08 WIB): 8/8 live test lulus**, termasuk Semantic Scholar dengan key. Penyebab 429 sebelumnya: run terakhir (08.56 WIB) berjalan sebelum email persetujuan key terkirim (~09.00 WIB), sehingga key belum aktif. Kelima provider API kini terbukti bekerja dengan API asli.

## 3. Temuan
- **Semantic Scholar** `/paper/search` hanya menerima teks polos dan kata bertanda hubung tidak menghasilkan apa pun (dokumentasi resmi). Translator mengganti tanda hubung dengan spasi dan memberi peringatan.
- **OpenAlex** mendukung boolean di `search`, tetapi pencarian dikenai biaya 10× list+filter (R25), dan filter `title.search` berstatus deprecated (R26).
- Filter pasca-ambil hanya memeriksa judul dan abstrak yang tersedia (R27). UI selalu menampilkan berapa hasil yang dibuang.

## 4. Files Created
- Engine: `academic_retrieval/query_translator/__init__.py`, `deduplication/__init__.py`, `orchestrator/__init__.py`, `cache/__init__.py`, `bibliometrics/__init__.py`, `api/v1/search.py`; test `tests/test_query_translator.py`, `tests/test_deduplication.py`, `tests/test_search.py`
- Desktop: `Domain/Search/SavedSearch.cs`, `Application/Search/{SearchPorts,SearchHistoryService,HistoryJsonContext}.cs`, `Shared/Engine/SearchDtos.cs`, `Infrastructure/Engine/EngineSearchClient.cs`, `Infrastructure/Persistence/{AppDatabase,SqliteSearchHistoryStore}.cs`, `Desktop/Components/Pages/{Search,SearchHistoryPage}.razor`, `Directory.Build.targets`, 5× `packages.lock.json`; test `SearchHistoryTests.cs`, `SearchIntegrationTests.cs`
- `docs/phase3-report.md`

## 5. Files Modified
Provider Crossref/OpenAlex/PubMed/S2/Scopus (memakai translator; lookup PMID untuk OpenAlex & S2), `metadata_normalizer` (field query baru), `_http_base.py`, `application.py`, `config/settings.py` (`cache_ttl_hours`), `api/v1/providers.py`, `tests/live/test_live_providers.py`, `EngineProcessManager.cs`, `AppDbContext.cs`, `ProviderDtos.cs`, `MauiProgram.cs`, `MainLayout.razor`, `_Imports.razor`, `PersistenceTests.cs`, `build-dotnet-core.yml`, docs 07/08/13/22/23, README docs, CHANGELOG. Dihapus: `SearchPreview.razor` (digantikan halaman Pencarian).

## 6. Known Issues
| ID | Masalah | Status |
|---|---|---|
| K8 | Halaman Pencarian, Riwayat, API Akademik baru terbukti ter-compile; belum dijalankan interaktif | Spike T470 / Mac |
| K10 | Progres memakai polling, bukan SSE seperti di kontrak awal | Keputusan (docs/08 diperbarui) |
| K11 | Job pencarian disimpan di memori engine (maks 20); setelah engine restart, hasil lama harus dijalankan ulang (cepat lewat cache) | Diterima; snapshot permanen menunggu kebijakan lisensi data (docs/07 `snapshot_ref`) |
| K12 | Ekspor hasil terpilih (FR-RES-05) dan "kirim ke verifikasi" belum ada | Phase 5 (Reporting) |
| K13 | Proyek MAUI tidak memakai lock file (TFM per OS); `Microsoft.Extensions.Logging.Debug` masih floating | Pin sebelum rilis |
| K6 | Action GitHub belum dipin SHA | Sebelum rilis |

## 7. Decisions Made
- Sintaks query satu kotak (gaya Google/OpenAlex) alih-alih *query builder* visual pada MVP; builder visual bisa menyusul dan tetap menghasilkan AST yang sama.
- Setiap pencarian otomatis masuk riwayat lokal (identik = satu entri); pengguna bisa menghapusnya.
- Skema app.db berupa skrip SQL berversi, bukan EF migrations (tidak butuh dotnet-ef, mudah dibaca terhadap docs/07, diuji round-trip).
- Urutan berdasarkan sitasi selalu menyebut satu provider (`citations:<provider>`).

## 8. Blockers & Yang Dibutuhkan dari Anda
1. ~~GitHub Secrets OpenAlex, Elsevier, Semantic Scholar~~ ✅ semua terisi dan lulus live (2026-12-05).
2. Spike T470 (`scripts\spike-windows.ps1 -LaunchApp`), sekarang mencakup Pencarian dan Riwayat.
3. Konfirmasi asumsi D13 = opsi 1.

## 9. Next Phase
**Phase 4 — Core AI Engine (HCV-RAG):** parsing dokumen (PDF/DOCX, pypdfium2 + pdfminer.six + python-docx), ekstraksi sitasi dan daftar pustaka (heuristik Python, D11), verifikasi keberadaan & metadata memakai orkestrator Phase 3, retrieval evidence (BM25 + dense, `ExactVectorIndex` sesuai ADR-0011), NLI DeBERTa, decision engine dengan abstensi, dan target performa di docs/13 §6. Fase ini butuh model diunduh pengguna; uji kinerja di T470 menjadi penting.
