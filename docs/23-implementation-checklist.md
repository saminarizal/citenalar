# 23 — Implementation Checklist

> Centang hanya bila **terbukti** (build/test log, tautan commit, atau catatan uji). Status saat ini: Phase 0 (dokumen) selesai draft; belum ada kode.

## Phase 0 — Planning
- [x] Analisis requirement (02)
- [x] Studi Celah.org & Publish or Perish (01, 05, 09)
- [x] Feasibility & kompatibilitas stack (03)
- [x] Provider matrix & API feasibility (05, 06)
- [x] Arsitektur, ADR, DB, API contract (04, 07, 08, adr/)
- [x] UI/UX, design system, sitemap, user flow (09–11)
- [x] Security, AI engine, HCV-RAG, dataset, experiment plan (12–16)
- [x] Testing, build, release, roadmap, backlog, risk (17–22)
- [x] D1 nama produk → CiteNalar (2026-12-05)
- [x] Keputusan D2–D12 (2026-12-05)
- [ ] **Persetujuan lanjut ke Phase 1**

## Phase 1 — Initialization
- [x] Repo publik `citenalar`, lisensi Apache-2.0 (D9)
- [ ] Branch protection, CODEOWNERS
- [x] `.gitignore` (models/, datasets/raw, *.db, .env), `.env.example`
- [x] Solution .NET 10: Desktop, Domain, Application, Infrastructure, Shared, Tests (CI: 20 test lulus di 3 OS)
- [x] Proyek Python (uv, ruff, mypy, pytest)
- [x] Astro skeleton + Tailwind + i18n
- [x] Design tokens pipeline
- [x] CI: build-windows, build-macos, test-ai-engine, build-website, build-dotnet-core
- [ ] Spike CN-002/003/004: CI Windows ✅, CI macOS build ✅, spike ML macOS ❌ (B5/D13), T470 interaktif ⏳ — lihat phase1-report.md
- [ ] ADR diperbarui sesuai hasil spike

## Phase 2 — Academic Retrieval
- [x] Crossref (live lulus 2026-12-05) · [x] PubMed (live lulus 2026-12-05)
- [x] OpenAlex live · [x] S2 live (2026-12-05, dengan key)
- [x] Scopus live (D5, 2026-12-05, dari runner CI tanpa insttoken)
- [x] GS browser-assisted + import
- [x] Import BibTeX/RIS/CSV/JSON
- [x] Rate limiter, retry/backoff, circuit breaker
- [x] API Settings + SecureStorage (build 3 OS; uji interaktif di T470/Mac tertunda)

## Phase 3 — Unified Search
- [x] Translator + warnings (5 provider) · Orchestrator (paralel, parsial, cancel, timeout) · Normalisasi + provenance · Dedup (CN-023) · Cache engine.db · History app.db · Bibliometrics dasar
- [x] Live lintas sumber (Crossref + PubMed, 2026-12-05) · [x] OpenAlex & Scopus live (boolean, PMID, ISSN) · [x] S2 live
- [ ] Uji interaktif halaman Pencarian & Riwayat di T470/Mac

## Phase 4 — Core AI Engine
- [x] Parsing & extraction · Metadata verification · Semantic · Hybrid retrieval · NLI · Decision engine · Template explanation · Lab runner (2026-12-05)
- [x] Model asli lulus di Windows & macOS CI (revision dipin) · vertical slice M-A lulus live
- [ ] Gate "M1/M2/M3/M6/M7 pada dev set": runner siap; dev set DS-SUPPORT belum ada (D8/riset). Pembanding eksternal: workflow `lab-scifact` (manual)
- [x] Job verifikasi dokumen (`/v1/verify`, Phase 5a)
- [ ] Full-text OA · kalibrasi · M4/M5 · RAG explanation

## Phase 5 — Desktop
- [x] Layout & tema (navigasi berkelompok, indikator proyek) · Dashboard (angka nyata + empty state) · Search UI (Phase 3)
- [x] Workspace: proyek, impor dokumen (dedup sha256, batas 50 MB), hapus aman · Verification UI 5 langkah · Evidence panel 13 bagian · Riwayat verifikasi offline · Ekspor HTML/CSV/JSON · Model AI (unduh/cek integritas/hapus)
- [x] Build & tes CI Windows/macOS/Linux (2026-12-05) — termasuk tes integrasi .NET↔engine parse + job verifikasi
- [ ] Uji interaktif di T470 (Windows) dan Mac · i18n `.resx` (UI masih bahasa Indonesia) · audit a11y (keyboard/kontras/screen reader) · Settings umum (folder data, backup) · Evidence Explorer lintas job

## Phase 6 — Research
- [x] Perangkat DS-META (seed Crossref beku + perturbasi terkontrol + fabrikasi sintetis, metrik subtugas metadata) · tuning kebijakan M1 di val · workflow `lab-meta` (evaluasi provider)
- [x] Perangkat anotasi DS-SUPPORT (kandidat dari dokumen OA, CSV buta, κ Cohen + CI, α Krippendorff, adjudikasi) · guideline v0.1 (docs/25)
- [x] Perbandingan langsung M7 vs M6 di `lab-scifact`
- [ ] SLR + PRISMA 2020 · Research gap & novelty disetujui pembimbing · Pilot anotasi 50 item + κ · Guideline v0.2 · Dataset DS-SUPPORT v1.0 · Baseline M1–M7 pada DS-SUPPORT · Ablation · Error analysis · M4/M5 (D7)

## Phase 7 — Build
- [x] Engine packs (core + ML terpisah, manifest, sha256 per berkas) · smoke + tes .NET→runtime terbundel di Windows & macOS CI
- [x] Installer Win x64 (Inno Setup, per-pengguna, komponen ML opsional) — instal diam, aplikasi menjalankan engine terbundel, uninstall: lulus di CI
- [x] DMG arm64 (ad-hoc signed) — engine di dalam `.app`, aplikasi menjalankan engine terbundel: lulus di CI
- [ ] Signing Windows (D3) · Developer ID + notarisasi macOS (D3/D4) · Uji perangkat nyata (T470, Mac) · ML pack unduhan terpisah · evaluasi ONNX Runtime

## Phase 8 — Website
- [x] Semua route sitemap docs/11 (ID + EN, 41 halaman) · dokumentasi pengguna 5 halaman · changelog dari CHANGELOG.md
- [x] Download center dari GitHub Releases saat build (tanpa draft, tanpa aset fiktif; empty state jujur) · SHA-256 dari SHA256SUMS.txt/digest GitHub
- [x] CI: unit test data rilis, build dengan fixture + data asli, cek tautan internal, Lighthouse (aksesibilitas/best-practices/SEO ≥ ambang)
- [ ] Deploy (GitHub Pages/Cloudflare Pages) + domain — menunggu persetujuan & keputusan domain · audit a11y manual dengan pembaca layar

## Phase 9 — Release
- [ ] Security/perf/E2E/UAT · Docs · Persetujuan rilis publik · Definition of Done §46
