# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) dan [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Phase 0: dokumentasi perencanaan (SRS, arsitektur, 10 ADR, rencana riset) di `docs/`.
- Phase 2: provider Crossref, OpenAlex, PubMed, Semantic Scholar, Scopus (rate limit, retry, circuit breaker, log permintaan teredaksi); Google Scholar via browser + impor; impor BibTeX/RIS/CSV/CSL-JSON; halaman API Akademik (SecureStorage) dan Pencarian (pratinjau); live test provider terjadwal.
- Phase 1: struktur monorepo, lisensi Apache-2.0, skeleton AI Engine (FastAPI, handshake + token loopback), solution .NET 10 (Clean Architecture + MAUI Blazor Hybrid + MudBlazor), skeleton website Astro, design tokens, workflow CI.

### Changed
- Nama produk: VeriCite → **CiteNalar** (ADR-0009).
