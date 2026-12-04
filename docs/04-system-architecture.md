# 04 — System Architecture

> Status: Draft Phase 0 · Keputusan terkait: ADR-0001 s.d. ADR-0010

## 1. Context (C4 Level 1)

```mermaid
flowchart LR
  U[Peneliti / Pengguna] -->|UI| D[CiteNalar Desktop<br/>.NET MAUI Blazor Hybrid]
  D -->|HTTP loopback + token| E[CiteNalar AI Engine<br/>Python FastAPI]
  E -->|HTTPS, metadata/query saja| P1[Crossref]
  E --> P2[OpenAlex]
  E --> P3[PubMed / PMC]
  E --> P4[Semantic Scholar]
  E --> P5[Scopus / Elsevier]
  U -.->|browser sendiri, manual| GS[Google Scholar]
  GS -.->|BibTeX/RIS/PoP export| D
  D -->|cek update| GH[GitHub Releases]
  W[citenalar.org<br/>Astro static] -->|link download| GH
  E -->|unduh model| HF[Hugging Face Hub]
```

Prinsip: **semua pemrosesan dokumen & AI di mesin pengguna**; ke internet hanya query/metadata (dan unduhan model/update).

## 2. Container (C4 Level 2)

| Container | Teknologi | Tanggung jawab |
|---|---|---|
| CiteNalar.Desktop | .NET 10 MAUI Blazor Hybrid, MudBlazor | UI, navigasi, state, orkestrasi job, secure storage, lifecycle engine |
| CiteNalar.Application | C# class library | Use case (CQRS ringan), validasi, port interface |
| CiteNalar.Domain | C# class library | Entity, value object, aturan domain (status verifikasi, dedup rule) |
| CiteNalar.Infrastructure | C# | EF Core SQLite (`app.db`), HTTP client ke engine, secure storage adapter, file system, updater |
| CiteNalar.Shared | C# | DTO kontrak API engine (dihasilkan dari OpenAPI), i18n resource |
| AI Engine | Python 3.12, FastAPI | Provider akademik, orchestrator, normalisasi, dedup, dokumen, HCV-RAG, bibliometrics, Lab |
| Engine stores | SQLite `engine.db`, FAISS index, file cache | Cache metadata/abstrak, evidence chunks, vektor |
| Website | Astro static | Informasi, dokumentasi, distribusi |

### Mengapa provider di Python (bukan .NET)?
Orkestrator, normalisasi, dedup, dan evidence retrieval dipakai **bersama** oleh pipeline HCV-RAG dan Lab eksperimen (reproducibility: satu implementasi untuk produk & eksperimen tesis). .NET fokus pada UI dan penyimpanan state aplikasi. Lihat ADR-0002.

## 3. Clean Architecture (.NET)

```
CiteNalar.Desktop (Presentation: Razor pages, MudBlazor, ViewModels)
        │ depends on
CiteNalar.Application (UseCases, Ports: IEngineClient, IProjectRepository, ISecretStore, IUpdateService)
        │ depends on
CiteNalar.Domain (Entities, ValueObjects, DomainServices, DomainEvents)
        ▲ implemented by
CiteNalar.Infrastructure (EF Core, EngineHttpClient, MauiSecretStore, GitHubReleaseUpdater)
```

Aturan dependensi: Domain tidak bergantung pada apa pun; Application hanya pada Domain; Infrastructure & Desktop pada Application. DI via `MauiProgram.CreateBuilder()`.

Struktur Python mengikuti layout di Master Prompt §40 dengan lapisan: `api/` (router) → `core/` (use case/service) → modul domain (`academic_retrieval/`, `nli/`, ...) → adapter (`providers/`, storage).

## 4. Kepemilikan Data (resolusi konflik tulis .NET vs Python)

| Store | Pemilik tulis | Pembaca | Isi |
|---|---|---|---|
| `app.db` (SQLite, EF Core) | **.NET saja** | .NET | projects, documents (metadata file), references, verification_jobs, verification_results (hasil final), reports, settings, audit_logs, search_history |
| `engine.db` (SQLite) | **Python saja** | Python | metadata_cache, provider_health, search_results mentah, evidence_chunks, semantic_scores, nli_predictions, experiment_runs |
| `faiss/*.index` | Python | Python | Vektor evidence |
| `files/` | .NET menulis upload; Python membaca (read-only path yang diberikan .NET) | keduanya | Dokumen pengguna |
| OS Secure Storage | .NET | .NET → diteruskan ke engine per-request via header/IPC memori | API key |

Tidak ada proses yang menulis ke DB milik proses lain → tidak ada konflik lock. Hasil engine dikembalikan via API lalu dipersist oleh .NET. Lihat ADR-0003.

## 5. Komunikasi Desktop ↔ Engine

- Transport: HTTP/1.1 di `127.0.0.1:<port dinamis>`; tidak pernah `0.0.0.0`.
- Auth: token acak 256-bit dibuat engine saat start, dikirim ke parent via stdout handshake satu kali; setiap request membawa `Authorization: Bearer <token>`.
- Job panjang (verifikasi, pencarian multi-provider): `POST` → `job_id`; progres via Server-Sent Events `GET /v1/jobs/{id}/events`; cancel `DELETE /v1/jobs/{id}`.
- Credential provider: dikirim .NET ke engine saat start melalui `PUT /v1/providers/{id}/credentials` (disimpan di memori engine saja, tidak ke disk/log).
- Kontrak: OpenAPI 3.1 (lihat 08), DTO C# di-generate (NSwag/Kiota — dipilih Phase 1).

## 6. Pipeline Pencarian (ringkas)

`Query → Provider selection → Capability validation → Query translation → Parallel requests (rate limiter per provider, retry + exponential backoff + circuit breaker) → Normalization → Identity resolution → Dedup → Cross-source comparison → Ranking → Cache → Results`

## 7. Pipeline HCV-RAG (ringkas, detail di 14)

`Document → Parse → Sentence/claim + citation extraction → Ref mapping → Metadata verification (multi-source) → Evidence acquisition (abstract / legal full-text / user doc) → Chunk + BM25 + FAISS → RRF → (rerank) → NLI → Decision engine (thresholds, abstention) → Explanation (template / RAG lokal) → Report`

## 8. Deployment View

```
Windows:  %LOCALAPPDATA%\CiteNalar\{app.db, engine\, models\, files\, logs\}
macOS:    ~/Library/Application Support/CiteNalar/{...}
Install:  EXE installer (unpackaged) / MSIX (opsional) ; DMG (arm64)
```

## 9. Cross-cutting

| Concern | Pendekatan |
|---|---|
| Logging | .NET: `Microsoft.Extensions.Logging` + file sink; Python: `structlog` JSON; redaksi key/token |
| Error handling | Kode error terstandar (`PROVIDER_RATE_LIMITED`, `AUTH_REQUIRED`, `SUBSCRIPTION_REQUIRED`, ...) dipetakan ke pesan i18n |
| Konfigurasi | `appsettings.json` (non-secret) + secure storage (secret) |
| Observability lokal | Status bar: internet, engine, provider; halaman Activity Logs |
| Update | GitHub Releases API → unduh → verifikasi SHA-256 + signature → installer |
| i18n | `.resx` (.NET) ; pesan engine berupa kode, diterjemahkan di UI |

## 10. Risiko Arsitektur Utama

1. Ukuran bundle Python+PyTorch → mitigasi runtime pack (ADR-0004).
2. Dua bahasa = dua toolchain → kontrak OpenAPI + contract test di CI.
3. WebView (Blazor Hybrid) bergantung WebView2 di Windows → installer memastikan WebView2 Runtime.
4. Notarization macOS untuk binary Python nested → semua `.so/.dylib` ditandatangani dengan hardened runtime (uji awal Phase 7).
