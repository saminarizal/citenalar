# CiteNalar — Laporan Phase 1 (Project Initialization)

> Tanggal: 2026-12-05 · Repo: https://github.com/saminarizal/citenalar (publik, Apache-2.0)
> Status: **Infrastruktur proyek selesai; spike Windows di CI lulus; satu blocker teknis baru di macOS (B5)**. Gate keluar Phase 1 menunggu spike di T470.

## 1. Completed Tasks
| Item | Hasil |
|---|---|
| Monorepo sesuai struktur §40 (nama CiteNalar) | ✅ |
| LICENSE Apache-2.0, NOTICE, README, ARCHITECTURE, SECURITY, CHANGELOG, .gitignore, .env.example, .editorconfig | ✅ |
| AI Engine Python 3.12 (uv, FastAPI): handshake stdout, bind 127.0.0.1 port dinamis, token Bearer 256-bit, cek Host, watchdog parent PID, `/v1/health`, `/v1/system/hardware`, `/v1/system/shutdown`, kontrak `BaseAcademicProvider` | ✅ |
| Parser PDF/DOCX pengganti PyMuPDF (pypdfium2, pdfminer.six, python-docx) | ✅ terpasang & teruji |
| Solution .NET 10 (`CiteNalar.slnx`): Domain, Application (ports), Infrastructure (EngineProcessManager, EngineHttpClient, EF Core SQLite), Shared (DTO + parser handshake), Tests | ✅ |
| Desktop MAUI Blazor Hybrid + MudBlazor 9.14: shell, tema dari design tokens, dashboard status engine nyata, halaman About, SecureStorage adapter | ✅ |
| Website Astro 7 + Tailwind 4 (ID/EN, light/dark), tanpa link unduhan palsu | ✅ |
| Design tokens → CSS (web & desktop) + C# (`build-tokens.mjs`, mode `--check` di CI) | ✅ |
| CI: test-ai-engine, build-dotnet-core, build-windows, build-macos, build-website; Dependabot | ✅ |
| Skrip spike Windows + panduan (`scripts/spike-windows.ps1`, `docs/phase1-spike-guide.md`) | ✅ |
| `release.yml` | ⏭ Phase 7 (butuh signing & packaging) |

## 2. Test Results (bukti)
| Uji | Ubuntu | Windows | macOS arm64 (runner xcode-27) |
|---|---|---|---|
| Engine: ruff + mypy strict + pytest (11 test, termasuk proses nyata & watchdog) | ✅ CI + lokal | ✅ (setelah perbaikan test K4) | ✅ |
| .NET: 20 test (domain, handshake, EF Core SQLite, **integrasi .NET → engine Python nyata**, tanpa skip) | ✅ | ✅ | ✅ |
| Build/publish desktop MAUI | — | ✅ `win-x64` unpackaged (artefak CI, unsigned) | ✅ `net10.0-maccatalyst` (Xcode 27.2) |
| Spike ML pack | — | ✅ 7/7: torch 2.15.0+cpu, faiss 1.16.0, transformers 5.26.0, sentence-transformers 6.3.0, pdf, docx, **torch+faiss satu proses** | ⚠ 6/7: semua komponen lulus sendiri-sendiri (torch 2.15.0, faiss 1.16.0, transformers 5.26.0, sentence-transformers 6.3.0, pdf, docx); **torch+faiss satu proses → OMP Error #15** (B5) |
| Website build + `astro check` | ✅ | — | — |
| Design tokens sinkron | ✅ | — | — |

Belum diuji: aplikasi desktop dijalankan secara interaktif (Windows: T470; macOS: Mac fisik — D4).

## 3. Files Created
`LICENSE`, `NOTICE`, root docs, `global.json`, `ai-engine/**` (pyproject, uv.lock, app/, tests/), `desktop/**` (6 proyek), `website/**`, `design-system/**`, `.github/workflows/*.yml`, `.github/dependabot.yml`, `scripts/spike-windows.ps1`, `docs/phase1-spike-guide.md`, `docs/phase1-report.md`, placeholder README untuk models/datasets/experiments/research/installers.

## 4. Files Modified
`docs/23-implementation-checklist.md`, `docs/22-risk-assessment.md` (R21–R23), `docs/18-cross-platform-build.md` (runner & Xcode).

## 5. Known Issues
| ID | Masalah | Status |
|---|---|---|
| K1 | FastAPI 0.165 + opentelemetry-api 1.46 tidak kompatibel (signature `get_logger`) | Diatasi: pin `opentelemetry-api<1.46` |
| K2 | Workload MAUI terbaru (Mac Catalyst SDK 27.2) mewajibkan Xcode 27.2; `macos-15` hanya sampai 26.3 | Diatasi: runner `xcode-27` + pemilihan Xcode otomatis |
| K3 | Mac Catalyst SDK 27 mewajibkan UIKit scene lifecycle (MT7199) | Diatasi: `UIApplicationSceneManifest` + `SceneDelegate` |
| K4 | Di Windows, `python.exe` venv adalah launcher; socket dimiliki proses anak | Test diperbaiki (cek seluruh pohon proses); desain sudah benar (`Kill(entireProcessTree)`) |
| K5 | Peringatan analyzer CA1848/CA1873 (logging) | Kosmetik; dirapikan di Phase 2 |
| K6 | Action GitHub belum dipin ke commit SHA; actions Node 20 deprecated | Dependabot aktif; pin SHA sebelum release |
| K7 | Versi paket .NET floating (`10.0.*`, `17.*`) | Dikunci (`packages.lock.json`) di Phase 2 |

## 6. Blockers & Keputusan Baru
**B5 — Konflik OpenMP torch × faiss-cpu di macOS arm64.** Kedua wheel membawa `libomp` masing-masing; memuat keduanya di satu proses menghentikan proses (OMP Error #15). Workaround `KMP_DUPLICATE_LIB_OK=TRUE` **ditolak** karena menurut pesan OpenMP sendiri dapat menyebabkan crash atau hasil yang salah — tidak dapat diterima untuk eksperimen tesis. Opsi (keputusan **D13**):
1. *VectorIndex abstraction + exact search berbasis torch/numpy* untuk korpus evidence per job (umumnya ribuan chunk; exact search cukup cepat), FAISS dipakai di Lab untuk korpus besar di Windows/Linux. **Rekomendasi.**
2. FAISS di subprocess worker terpisah (tetap FAISS di semua OS; kompleksitas IPC).
3. Uji urutan import/build faiss alternatif lebih dulu (spike tambahan), baru putuskan.

**R22 — Process.Start di aplikasi Mac Catalyst belum terbukti.** Test integrasi .NET lulus di macOS (test host `net10.0`), tetapi aplikasi Mac Catalyst berbasis UIKit dan belum diuji menjalankan engine. Perlu Mac fisik (D4).

## 7. Decisions Made
- Runner macOS = `xcode-27` (arm64). Python dikunci 3.12; lingkungan uv dibatasi ke Windows, Linux, macOS arm64 (ADR-0008).
- Engine dijalankan saat pengembangan via `CITENALAR_ENGINE_PYTHON` + `CITENALAR_ENGINE_DIR`; tanpa itu UI jujur menampilkan "belum dikonfigurasi".
- macOS: App Sandbox dimatikan sementara (Developer ID), ditinjau di Phase 7.
- Konsep logo CiteNalar (C-kurung + titik premis→kesimpulan) diimplementasikan sebagai ikon/favicon awal.

## 8. Next Phase
**Selesaikan gate Phase 1:** jalankan `scripts\spike-windows.ps1 -LaunchApp` di T470 dan kirim `spike-results\windows-*.md`; putuskan D13.
**Phase 2 — Academic Retrieval:** Crossref, OpenAlex, PubMed, Semantic Scholar (+ Scopus), import BibTeX/RIS/CSV/JSON, rate limiter + retry + circuit breaker, halaman Academic API Settings dengan SecureStorage, live test terjadwal.
