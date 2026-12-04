# CiteNalar — Laporan Phase 0 (Project Planning)

> Tanggal: 2026-12-05 · Status: **Keputusan D1–D12 lengkap · menunggu "mulai" untuk Phase 1** · Belum ada source code yang ditulis.

## 1. Executive Summary
CiteNalar layak dibangun sebagai aplikasi desktop local-first dengan stack yang ditetapkan (.NET 10 MAUI Blazor Hybrid + MudBlazor 9 + Python FastAPI engine), **dengan lima penyesuaian**: (1) macOS hanya Apple Silicon, (2) Google Scholar hanya manual import, (3) Scopus kondisional (entitlement), (4) runtime AI dikemas sebagai pack terpisah, (5) target dataset diperkecil agar realistis untuk S2. Nama kerja "VeriCite" **sudah diganti menjadi CiteNalar** (D1, 2026-12-05) karena bentrok dengan produk Turnitin (2018) dan benchmark verifikasi sitasi Liu et al. (28 Nov 2026). Temuan yang masih terbuka: **novelty HCV-RAG tumpang tindih** dengan ≥5 karya 2026 sehingga kontribusi tesis harus dipersempit melalui SLR.

## 2. Product Scope (v1)
Search multi-sumber · import/export bibliografi · workspace & dokumen · verifikasi sitasi HCV-RAG (8 status) · evidence explorer · laporan · bibliometrik dasar · Lab eksperimen · model management · website distribusi.

## 3. MVP Scope
| Masuk MVP | Ditunda |
|---|---|
| Windows x64 (diuji di T470); macOS arm64 build via CI | Windows ARM64, macOS Intel |
| Crossref, OpenAlex, PubMed, Semantic Scholar, **Scopus (Should; level akses tergantung entitlement)**; GS manual import; import BibTeX/RIS/CSV/JSON | Excel/EndNote/Zotero/Mendeley import, Lens/WoS |
| Pencarian paralel, translator dasar, dedup, history, bibliometrik dasar | Snapshot compare, citation network |
| Parse PDF/DOCX, ekstraksi sitasi & bibliografi, mapping | OCR PDF scan |
| HCV-RAG S1–S5 + S7 + template explanation + abstention | RAG generatif lokal, kalibrasi penuh (Should) |
| Evidence explorer, laporan PDF/CSV/JSON | Export SLR/PRISMA khusus |
| Lab: M1, M2, M3, M6, M7 + ablation + provider eval | M4/M5 via LLM lokal/Ollama (Should, D7) |
| Model management (unduh/checksum/hapus), settings, offline mode, audit log, ID/EN, light/dark | Updater otomatis (Should) |

## 4. Proposed Architecture
Desktop (.NET, Clean Architecture) ↔ HTTP loopback + token ↔ AI Engine (Python). Provider akademik di engine. `app.db` milik .NET, `engine.db`+FAISS milik Python. Detail: 04, ADR-0001–0010.

## 5. Technology Compatibility (ringkas)
✅ .NET 10 LTS (s.d. Nov 2028) · ✅ MAUI 10 (EOS Mei 2027 → rencana upgrade) · ✅ MudBlazor 9.x · ✅ faiss-cpu (Win x64/arm64, macOS x64/arm64) · ✅ DeBERTa-v3 NLI (MIT) · ❌ PyTorch macOS x64 (terakhir 2.2.x) · ✅ pypdfium2 + pdfminer.six menggantikan PyMuPDF (Apache-2.0-compatible, D9) · ⚠ Mac Catalyst butuh Mac/Xcode.

## 6. Academic Provider Feasibility
GO: Crossref (polite pool), OpenAlex (key wajib, 1 USD/hari gratis), PubMed (3→10 rps dengan key), Semantic Scholar (1 RPS dengan key). GO-CONDITIONAL: Scopus. NO-GO otomatis: Google Scholar/Profile. Detail: 05, 06.

## 7. Estimated Resource Requirements
- Waktu: ±30–38 minggu kalender (1 pengembang, ±20–25 jam/minggu) — 20.
- Perangkat: T470 cukup untuk dev & inferensi CPU model base; **perlu akses Mac Apple Silicon** untuk uji; komputasi tambahan opsional untuk eksperimen besar.
- Manusia: 2 anotator (+1 adjudikator/pembimbing) untuk 800–1.500 pasangan.
- Pengguna akhir (estimasi, wajib benchmark): min 8 GB RAM/5 GB disk; rekomendasi 16 GB+.

## 8. Estimated Operational Costs
Minimum realistis ≈ **99 USD/tahun (Apple) + domain .org**, bila repo publik, website di tier gratis, dan Windows dirilis unsigned/SignPath. Tambahan bila memilih sertifikat Windows komersial atau LLM API untuk baseline. Detail: 19 §6.

## 9. Research Feasibility
Masalah valid dan sangat aktual; namun literatur 2026 padat (CiteTracer, HALLMARK, SciCiteVal, VeriCite-Liu, RefVerifier). Kandidat kontribusi: N1 pipeline lokal model kecil vs LLM-judge (akurasi–biaya–privasi, khususnya FPR), N2 abstention terkalibrasi, N3 provider ablation, N4 cross-lingual ID→EN. Wajib SLR + persetujuan pembimbing sebelum framework dibekukan. Detail: 14 §8, 15, 16.

## 10. Security Risks (top)
Kebocoran dokumen ke API eksternal (consent per aksi) · API key di log/DB (secure storage + redaksi) · proses lokal lain memanggil engine (loopback + token + Host check) · supply chain model/runtime (SHA-256 + signature, safetensors) · prompt injection pada mode RAG (keputusan deterministik). Detail: 12.

## 11. Technical Risks (top)
Ukuran bundle PyTorch · notarization binary Python nested · tidak ada Mac untuk uji · Windows signing geo-restricted · akurasi NLI umum di domain sains · scope creep. Detail: 22.

## 12. Blockers
| ID | Blocker | Dampak | Butuh |
|---|---|---|---|
| B1 | ~~Nama produk bentrok~~ → **Selesai**: diganti CiteNalar. Sisa: cek merek resmi & amankan domain `citenalar.org` | Branding publik | Pemilik |
| B2 | Tidak ada perangkat macOS untuk build-uji | macOS tidak boleh diklaim didukung | Cari Mac pinjaman/lab sebelum Phase 7 (D4) |
| B3 | Windows code signing (Artifact Signing tidak tersedia untuk lokasi Anda) | Peringatan SmartScreen | Diterima untuk rilis awal (D3); SignPath dicek Phase 7 |
| B4 | Novelty belum tervalidasi | Risiko tesis | SLR + konfirmasi pembimbing (D12) |

## 13. User Decisions (D1–D12 diputuskan 2026-12-05)
| ID | Keputusan | Catatan |
|---|---|---|
| D1 | ✅ **Diputuskan: CiteNalar** (2026-12-05) | Lanjutkan cek PDKI/DJKI, WIPO, USPTO dan registrasi domain sebelum branding publik |
| D2 | ✅ macOS Intel **tidak didukung** (MVP & v1) | ADR-0008 Accepted |
| D3 | ✅ Windows: rilis awal **unsigned + panduan SmartScreen**; ajukan SignPath Foundation (OSS) saat repo publik | Kelayakan SignPath dicek Phase 7 |
| D4 | ✅ Apple Developer Program **dibeli di Phase 7**; cari Mac Apple Silicon pinjaman/lab untuk uji | Build macOS via CI sampai saat itu |
| D5 | ✅ Pengguna **memiliki Elsevier API key**. Status entitlement (subscriber vs non-subscriber) belum diketahui → ditentukan lewat Test Connection dari jaringan kampus di Phase 2 | Scopus naik ke MVP (Should). Key **hanya** disimpan di OS secure storage, tidak di repo/dokumen |
| D6 | ✅ **PyTorch untuk MVP**; ONNX Runtime dievaluasi di Phase 7 (ukuran installer) | ADR-0004 |
| D7 | ✅ **LLM lokal (Ollama)** untuk M4/M5 & RAG explanation; API eksternal hanya bila disetujui pembimbing & ada anggaran | ADR-0010 |
| D8 | ✅ Domain **CS/AI + biomedis OA**; **800–1.500 pasangan** beranotasi; 2 anotator + 1 adjudikator | Nama anotator masih perlu ditetapkan (open item) |
| D9 | ✅ Repo **publik, lisensi Apache-2.0**; PyMuPDF **diganti** pypdfium2 + pdfminer.six | ADR-0007 Accepted |
| D10 | ✅ **Mulai dari nol** (repo baru `citenalar`); kode CiteGuard AI tidak dimigrasikan dan tidak dihapus | — |
| D11 | ✅ **Heuristik Python** (tanpa runtime Java) | GROBID boleh dipakai sebagai pembanding di Lab |
| D12 | ✅ Usulan inti **N1 (pipeline lokal model kecil vs LLM-judge) + N2 (abstention terkalibrasi)**, N3/N4 sebagai pelengkap — **menunggu konfirmasi pembimbing** setelah SLR | Gate sebelum framework dibekukan |

## 14. Development Roadmap
Phase 1 (2 mgg) → 2 (3–4) → 3 (3) → 4 (5–6) → 5 (5–6) → 6 riset paralel + 6b (4–6) → 7 (2–3) → 8 (2) → 9 (2). Detail: 20.

## 15. Implementation Checklist
Lihat 23. Phase 0: semua dokumen draft ✅; D1–D12 ✅; persetujuan mulai Phase 1 ⏳.

---

## Laporan Phase 0
- **Completed tasks:** 36 item instruksi §45 tercakup dalam 23 dokumen + 10 ADR + laporan ini.
- **Files created:** `docs/00-phase0-report.md`, `docs/01…23-*.md`, `docs/adr/0001…0010-*.md`, `docs/README.md`.
- **Files modified:** — (belum ada repo/kode).
- **Test results:** tidak ada (belum ada kode). Verifikasi dilakukan terhadap dokumentasi resmi provider/teknologi per 2026-12-05.
- **Current progress:** Phase 0 draft selesai.
- **Known issues:** beberapa fakta bertanda ❓ (lisensi model embedding, ONNX Runtime macOS x64, ketersediaan domain, kuota hosting) diverifikasi di Phase 1.
- **Decisions made:** Accepted — ADR-0001, 0004, 0005, 0007, 0008, 0009, 0010. Proposed (dikonfirmasi saat Phase 1 dimulai) — ADR-0002, 0003, 0006.
- **Update 2026-12-05:** D1 diputuskan, produk berganti nama menjadi CiteNalar (ADR-0009 Accepted); seluruh dokumen, namespace, repo, dan nama installer diperbarui.
- **Update 2026-12-05 (2):** D2–D12 diputuskan; ADR-0004, 0007, 0008, 0010 → Accepted; Scopus masuk MVP (Should).
- **Next phase:** Phase 1 — Project Initialization, setelah persetujuan pengguna untuk memulai.
