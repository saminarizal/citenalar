# CiteNalar

**Discover. Verify. Reason.**

CiteNalar adalah aplikasi desktop *local-first* untuk pencarian literatur multi-sumber, verifikasi sitasi, dan deteksi halusinasi sitasi berbasis bukti (framework riset **HCV-RAG**). Proyek ini sekaligus artefak penelitian tesis Magister di bidang Artificial Intelligence.

> **Status: Phase 1 (Project Initialization).** Belum ada rilis. Belum ada platform yang dinyatakan didukung — lihat [docs/23-implementation-checklist.md](docs/23-implementation-checklist.md).

## Prinsip
- Dokumen riset diproses dan disimpan **di komputer pengguna**. Ke internet hanya query/metadata ke penyedia akademik yang dipilih pengguna.
- Tanpa akun CiteNalar, tanpa server AI pusat, tanpa AI gateway pihak ketiga.
- Tidak ada scraping Google Scholar, CAPTCHA bypass, atau paywall bypass.
- "Tidak ditemukan" ≠ "palsu"; *similarity* ≠ kebenaran; *citation count* tidak dijumlahkan lintas sumber.

## Struktur Repo
```
website/          Situs resmi (Astro, statis)
desktop/          Aplikasi .NET 10 MAUI Blazor Hybrid + MudBlazor (Clean Architecture)
ai-engine/        AI Engine lokal (Python 3.12, FastAPI) — provider akademik, HCV-RAG, Lab
design-system/    Design tokens (sumber tunggal untuk website & desktop)
docs/             Dokumentasi Phase 0 (SRS, arsitektur, ADR, rencana riset)
models/ datasets/ experiments/ research/   Placeholder; artefak besar TIDAK di-commit
installers/ scripts/ updater/ tests/
```

## Mulai (pengembang)
| Komponen | Prasyarat | Perintah |
|---|---|---|
| AI Engine | Python 3.12, [uv](https://docs.astral.sh/uv/) | `cd ai-engine && uv sync && uv run pytest` |
| Desktop | .NET 10 SDK + workload `maui` (Windows: VS 2022/2026; macOS: Xcode) | `dotnet build desktop/CiteNalar.sln` |
| Website | Node 22+ | `cd website && npm ci && npm run build` |
| Tokens | Node 22+ | `node design-system/build-tokens.mjs` |

Spike kompatibilitas di Windows: `scripts/spike-windows.ps1` (lihat [docs/phase1-spike-guide.md](docs/phase1-spike-guide.md)).

## Lisensi
Apache License 2.0 — lihat [LICENSE](LICENSE) dan [NOTICE](NOTICE).
