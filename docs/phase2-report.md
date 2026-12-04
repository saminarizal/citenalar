# CiteNalar — Laporan Phase 2 (Academic Retrieval)

> Tanggal: 2026-12-05 · Commit terakhir: `578f3cd` · Repo: https://github.com/saminarizal/citenalar
> Status: **Kode Phase 2 selesai dan hijau di CI pada 3 OS. Live test: Crossref dan PubMed lulus; OpenAlex, Semantic Scholar dan Scopus belum teruji live karena GitHub Secrets belum diisi (dilaporkan sebagai *skip*, bukan lulus).**
> Asumsi yang dipakai: D13 = opsi 1 (ADR-0011, VectorIndex abstraction). Koreksi bila tidak sesuai.

## 1. Completed Tasks
| Item | Hasil |
|---|---|
| Infrastruktur provider: `RatePolicy` + token bucket + semaphore per kelas endpoint, `RetryPolicy` (backoff eksponensial + jitter, hormati `Retry-After`, maks 3), `CircuitBreaker` (5 gagal → buka 30 dtk → half-open satu probe), pemetaan error HTTP → status provider, `RequestLog` dengan redaksi rahasia | ✅ teruji unit |
| `CrossrefProvider` (polite pool via `mailto`, cursor paging, `sort=score`) | ✅ unit + live |
| `OpenAlexProvider` (API key wajib sejak 13 Feb 2026, author dua langkah, batch DOI 50, `/rate-limit`) | ✅ unit · live menunggu secret |
| `PubMedProvider` (E-utilities esearch JSON + efetch XML via `defusedxml`, `tool`/`email`, 3→10 rps dengan key) | ✅ unit + live |
| `SemanticScholarProvider` (`x-api-key`, jendela offset <1000, `POST /paper/batch`) | ✅ unit · live menunggu secret (pool anonim kena 429) |
| `ScopusProvider` (`X-ELS-APIKey`/`X-ELS-Insttoken`, 401/403 → Authentication/Subscription Required, header kuota) | ✅ unit · live menunggu secret |
| Google Scholar: **tanpa scraping** — tautan pencarian/profil dibuka di browser pengguna + impor file | ✅ |
| Import BibTeX, RIS, CSV (sinonim kolom Publish or Perish/Scopus), CSL-JSON; batas 20 MB | ✅ teruji (termasuk aksen LaTeX) |
| API engine `/v1/providers/*`, `/v1/import/bibliographic`; kredensial hanya di memori engine, tidak pernah dikembalikan | ✅ |
| .NET: `IProviderClient` + `EngineProviderClient`, `ProviderCredentialService` (key hanya di SecureStorage OS → didorong ke engine saat start), `EngineCoordinator` | ✅ teruji integrasi |
| Halaman **API Akademik**: kategori A–D (referensi PoP) dipisah dari status akses aktual, simpan/hapus key, Test Connection, email kontak | ✅ build Windows & macOS |
| Halaman **Pencarian (pratinjau)**: pencarian satu sumber, jumlah sitasi selalu berlabel sumber dan tanggal (tidak dijumlahkan), GS dibuka di browser, impor file via FilePicker | ✅ build Windows & macOS |
| Workflow `live-providers.yml` (push pada kode provider, mingguan Senin 02:17 UTC, manual) | ✅ |

## 2. Test Results (bukti CI)
| Suite | Ubuntu | Windows | macOS arm64 |
|---|---|---|---|
| Engine pytest (62 test, ruff + mypy strict bersih) | ✅ | ✅ | ✅ |
| .NET `dotnet test` (21 test, termasuk `ProviderIntegrationTests` .NET ↔ engine nyata) | ✅ | ✅ | ✅ |
| Build MAUI (publish win-x64 / Mac Catalyst) | — | ✅ | ✅ |
| Spike ML | — | ✅ 7/7 | ✅ wajib 6/6; `torch_and_faiss_same_process` gagal sesuai ADR-0011 (dilaporkan sebagai *known issue*, tidak disembunyikan) |

`ProviderIntegrationTests` memverifikasi: daftar 7 provider dan statusnya; key tersimpan di secret store dan **tidak** dikembalikan engine; setelah engine di-restart, `PushAllAsync` memulihkan key; impor RIS; GS menolak pencarian otomatis (`QUERY_UNSUPPORTED`); OpenAlex tanpa key mengembalikan error terstruktur `not_configured`, bukan hasil kosong.

**Live test (run `47435000454`, 2026-12-05):**
| Provider | Hasil |
|---|---|
| Crossref | ✅ PASSED (polite pool, lookup DOI ada + DOI tidak ada, pencarian relevan) |
| PubMed | ✅ PASSED |
| Semantic Scholar | ⏭ SKIPPED — pool anonim sedang 429; butuh `S2_API_KEY` |
| OpenAlex | ⏭ SKIPPED — butuh `OPENALEX_API_KEY` |
| Scopus | ⏭ SKIPPED — butuh `ELSEVIER_API_KEY` (+ opsional `ELSEVIER_INSTTOKEN`) |

## 3. Temuan dari live test
- **Semantic Scholar menjawab 404 untuk DOI `10.1038/nature14539`** (LeCun dkk., *Deep learning*, Nature 2015) padahal paper itu ada di Crossref dan PubMed. Probe koneksi S2 semula memakai DOI ini sehingga gagal. Diperbaiki: probe memakai `/paper/search`, dan live test mengambil DOI dari hasil pencarian S2 sendiri. Implikasi untuk tesis: **cakupan lookup DOI berbeda antar-sumber**; "tidak ditemukan di satu sumber" tidak boleh dibaca sebagai "fabricated". Ini menguatkan aturan abstensi di HCV-RAG (dicatat sebagai R24).
- Crossref: parameter `select=language` tidak valid; cursor paging tanpa `sort=score` memberi urutan tidak relevan. Keduanya sudah diperbaiki dengan test regresi.

## 4. Files Created
- `ai-engine/app/academic_retrieval/` — `errors.py`, `http_client.py`, `rate_limiter/`, `provider_health/`, `metadata_normalizer/`, `providers/{_http_base,crossref,openalex,pubmed,semantic_scholar,scopus,google_scholar,external_import}_provider.py`, `registry.py`
- `ai-engine/app/api/v1/providers.py`
- `ai-engine/tests/providers/*`, `ai-engine/tests/fixtures/crossref/*`, `ai-engine/tests/live/test_live_providers.py`
- `.github/workflows/live-providers.yml`
- `desktop/CiteNalar.Shared/Engine/ProviderDtos.cs`, `desktop/CiteNalar.Application/Providers/{ProviderPorts,ProviderCredentialService}.cs`, `desktop/CiteNalar.Infrastructure/Engine/EngineProviderClient.cs`, `desktop/CiteNalar.Desktop/Services/EngineCoordinator.cs`, `desktop/CiteNalar.Desktop/Components/Pages/Settings/AcademicApis.razor`, `desktop/CiteNalar.Desktop/Components/Pages/SearchPreview.razor`, `desktop/CiteNalar.Tests/ProviderIntegrationTests.cs`
- `docs/phase2-report.md`

## 5. Files Modified
`ai-engine/pyproject.toml` (defusedxml, bibtexparser, rispy, email-validator), `ai-engine/app/application.py`, `ai-engine/app/core/errors.py`, `ai-engine/app/spike.py` (KNOWN_ISSUES), `desktop/CiteNalar.Infrastructure/Engine/EngineHttpClient.cs`, `MauiProgram.cs`, `Home.razor`, `MainLayout.razor`, `_Imports.razor`, `docs/23-implementation-checklist.md`, `docs/22-risk-assessment.md`, `docs/README.md`, `CHANGELOG.md`.

## 6. Known Issues
| ID | Masalah | Status |
|---|---|---|
| K8 | Halaman API Akademik & Pencarian baru terbukti *ter-compile* di CI; belum dijalankan interaktif (SecureStorage Windows/Keychain macOS di perangkat nyata belum diuji) | Diuji saat spike T470 dan di Mac (D4) |
| K9 | Kredensial didorong ke engine sekali per koneksi; bila engine crash dan di-restart oleh coordinator, push ulang terjadi otomatis — tetapi bila engine di-restart di luar coordinator, perlu buka ulang halaman | Diterima untuk pratinjau; dirapikan di Phase 3 bersama orchestrator |
| K10 | Pencarian pratinjau hanya satu sumber; dedup/merge belum ada | Rencana Phase 3 |
| K5, K7 | Peringatan analyzer logging dan `packages.lock.json` (.NET) yang dijanjikan di Phase 2 **belum** dikerjakan — lock file perlu dibuat dengan .NET SDK, yang tidak tersedia di workspace saya | Dibawa ke Phase 3 (dibuat lewat CI) |
| K6 | Action GitHub belum dipin SHA | Sebelum rilis |

## 7. Blockers & Yang Dibutuhkan dari Anda
1. **GitHub Secrets** (Settings → Secrets and variables → Actions) agar live test mencakup semua provider: `CITENALAR_CONTACT_EMAIL`, `OPENALEX_API_KEY`, `NCBI_API_KEY` (opsional), `S2_API_KEY`, `ELSEVIER_API_KEY`, `ELSEVIER_INSTTOKEN` (opsional). Key Elsevier yang pernah ditempel di chat sebaiknya **dirotasi dulu** di dev.elsevier.com, lalu key baru dimasukkan sebagai secret.
2. **Spike T470** (`scripts\spike-windows.ps1 -LaunchApp`) — sekarang juga menguji dua halaman baru.
3. Konfirmasi asumsi D13 = opsi 1.

## 8. Decisions Made
- Probe koneksi tidak boleh bergantung pada satu record tertentu.
- Skip live test selalu diberi alasan eksplisit "BUKAN lulus"; CI hijau tidak berarti semua provider teruji.
- Spike: kegagalan yang terdokumentasi ADR tetap dijalankan dan dilaporkan (`all_ok` tetap false), exit code memakai `required_ok`; bila suatu saat lulus, ditandai `known_issue_resolved` untuk peninjauan ADR.

## 9. Next Phase
**Phase 3 — Unified Search:** query translator per provider + warning, orchestrator paralel dengan batas waktu dan status per sumber, normalisasi, deduplikasi (DOI → PMID/arXiv → judul+tahun+penulis pertama), cache, riwayat pencarian di `app.db`, bibliometrik dasar (tanpa menjumlahkan sitasi lintas sumber), plus K5/K7.
