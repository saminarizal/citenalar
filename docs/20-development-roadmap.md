# 20 — Development Roadmap

> Status: Draft Phase 0 · Asumsi: 1 pengembang utama (pemilik tesis), ±20–25 jam/minggu. Durasi = estimasi kasar, direvisi di akhir setiap phase.

## 1. Prinsip Urutan
1. **Riset dulu untuk hal yang menentukan novelty** — SLR berjalan sejak Phase 0 dan harus selesai sebelum framework dibekukan.
2. **Engine sebelum UI** — pipeline HCV-RAG dan Lab bisa dievaluasi lewat CLI/API sebelum desktop UI lengkap, sehingga eksperimen tesis tidak menunggu UI.
3. **Windows dulu, macOS paralel di CI**.
4. Fitur kecil end-to-end (vertical slice) lebih awal: *cari DOI → verifikasi 1 sitasi → tampilkan evidence*.

## 2. Timeline

| Phase | Isi | Durasi | Gate keluar |
|---|---|---|---|
| 0 Planning | Dokumen ini + keputusan D1–D12 | selesai draft | Persetujuan pengguna |
| 1 Initialization | Repo, solution .NET, proyek Python (uv), Astro skeleton, CI dasar, **spike kompatibilitas** (18 §6) | 2 minggu | Spike lulus di Windows; build macOS CI hijau |
| 2 Academic Retrieval | Crossref, OpenAlex, PubMed, S2 (+Scopus bila D5), import BibTeX/RIS/CSV/JSON, GS manual import | 3–4 minggu | Live tests lulus & tercatat |
| 3 Unified Search | Translator, orchestrator, normalisasi, dedup, cache, history, bibliometrics dasar | 3 minggu | Dedup diuji pada set berlabel kecil |
| 4 Core AI Engine | Parsing, extraction, metadata verification, semantic, hybrid retrieval, NLI, decision engine, template explanation, Lab runner | 5–6 minggu | M1, M2, M3, M6, M7 dapat dijalankan pada dev set |
| 6a Research (paralel mulai Phase 2) | SLR & PRISMA, guideline, pilot anotasi, DS-META | berjalan paralel | Novelty disetujui pembimbing; κ pilot dilaporkan |
| 5 Desktop App | Layout, dashboard, search UI, workspace, verification UI, evidence explorer, reports, settings, model mgmt | 5–6 minggu | UAT internal |
| 6b Research Experiment | Anotasi penuh, baseline, ablation, provider eval, error analysis | 4–6 minggu | Tabel hasil aktual + CI |
| 7 Cross-Platform Build | Packaging engine, installer, signing, notarization, uji Mac nyata | 2–3 minggu | Installer lulus uji di perangkat nyata |
| 8 Website | Landing, download center, docs, research page, i18n | 2 minggu | Lighthouse & a11y lulus |
| 9 Production Release | Security/performance/E2E/UAT, docs, rilis | 2 minggu | Definition of Done (Master Prompt §46) |

**Total kasar:** ±30–38 minggu kalender (dengan paralelisme riset). Jalur kritis tesis: SLR → dataset → Phase 4 → 6b; jalur kritis produk: Phase 1 spike → 4 → 5 → 7.

## 3. Milestone

| Milestone | Isi | Perkiraan |
|---|---|---|
| M-A "Vertical slice" | DOI → metadata verify → NLI atas abstrak → hasil di CLI | akhir minggu ke-8 |
| M-B "Research-ready engine" | M1–M7 jalan di Lab pada dev set | minggu ke-16 |
| M-C "Alpha desktop" | Search + verify + evidence di Windows | minggu ke-22 |
| M-D "Thesis results" | Hasil eksperimen final | minggu ke-30 |
| M-E "Public beta" | Installer Windows (+ macOS bila teruji) + website | minggu ke-34+ |
