# Architecture (ringkas)

Rincian lengkap: [docs/04-system-architecture.md](docs/04-system-architecture.md) dan [docs/adr/](docs/adr/).

```
┌──────────────── CiteNalar Desktop (.NET 10 MAUI Blazor Hybrid) ───────────────┐
│ CiteNalar.Desktop (UI, MudBlazor) → CiteNalar.Application (use cases, ports)  │
│                                      ↑ implemented by                           │
│ CiteNalar.Infrastructure (EF Core app.db, EngineProcessManager, SecureStorage)  │
│ CiteNalar.Domain (entities, rules)   CiteNalar.Shared (DTO kontrak engine)      │
└───────────────┬────────────────────────────────────────────────────────────────┘
                │ HTTP 127.0.0.1:<port dinamis> + Bearer token sesi (stdout handshake)
┌───────────────▼──────── CiteNalar AI Engine (Python, FastAPI) ─────────────────┐
│ api/ → core/ → academic_retrieval/ (providers, orchestrator, …) · HCV-RAG     │
│ engine.db (SQLite) + FAISS — milik engine saja                                 │
└───────────────┬────────────────────────────────────────────────────────────────┘
                │ HTTPS: metadata/query saja
     Crossref · OpenAlex · PubMed · Semantic Scholar · Scopus
```

Aturan kunci:
1. **Satu penulis per database** (ADR-0003): `app.db` ← .NET, `engine.db` ← Python.
2. **Loopback-only + token** (ADR-0005).
3. **Keputusan verifikasi deterministik**; LLM lokal hanya untuk penjelasan opsional (ADR-0010).
4. **Dependensi Clean Architecture**: Domain ← Application ← Infrastructure/Desktop.
