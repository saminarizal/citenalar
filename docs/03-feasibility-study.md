# 03 — Feasibility Study

> Status: Draft Phase 0 · Diverifikasi terhadap sumber resmi per 2026-12-05. Setiap angka di bawah dapat berubah; cek ulang sebelum rilis.
> Legenda: ✅ layak · ⚠ layak dengan syarat · ❌ tidak layak/blocker · ❓ belum terverifikasi

## 1. Ringkasan Kelayakan

| Area | Status | Inti temuan |
|---|---|---|
| .NET 10 + MAUI Blazor Hybrid (Windows x64) | ✅ | .NET 10 = LTS (EOS 14 Nov 2028). MAUI 10 rilis 11 Nov 2025, EOS 11 May 2027 |
| MAUI Mac Catalyst (Apple Silicon) | ⚠ | Butuh Mac + Xcode untuk build & signing; min Mac Catalyst 15.0 di .NET 10 |
| MAUI Windows ARM64 | ⚠ | Ada known issue workload di win-arm64; tunda ke post-MVP |
| MudBlazor | ✅ | MudBlazor 9.x mendukung .NET 8/9/10 (Full Support); versi terbaru 9.14.0 (16 Nov 2026) |
| PyTorch macOS Intel x64 | ❌ | Wheel x86_64 macOS terakhir = PyTorch 2.2.x; Anaconda men-deprecate osx-64 sejak 15 Aug 2025 |
| FAISS (faiss-cpu) | ✅ | Wheel PyPI tersedia: Windows x86_64 & arm64, macOS x86_64 & arm64, Linux |
| Python runtime terbundel | ⚠ | Layak (python-build-standalone / PyInstaller), tetapi bundle dengan PyTorch bisa ratusan MB–>1 GB |
| Model NLI (DeBERTa-v3 NLI) | ✅ | Contoh: `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` lisensi MIT, ±369 MB safetensors |
| Code signing macOS | ⚠ | Apple Developer Program 99 USD/tahun; notarization tanpa biaya tambahan |
| Code signing Windows | ❌/⚠ | Azure Artifact Signing (Public Trust) tidak tersedia untuk individu di luar AS/Kanada; Indonesia tidak ada di daftar organisasi → perlu jalur lain |
| CI macOS | ⚠ | GitHub `macos-13` (Intel) dipensiunkan 4 Des 2025; `macos-15-intel` = runner Intel terakhir (s.d. ~Agustus 2027) |
| Provider akademik | ⚠ | Lihat 05/06: Google Scholar tanpa API resmi → manual import; Scopus tergantung entitlement; OpenAlex wajib API key + usage-based pricing |
| Riset (novelty) | ⚠ | Banyak karya 2026 yang tumpang tindih (CiteTracer, HALLMARK, SciCiteVal, VeriCite-Liu, RefVerifier) → novelty harus dipersempit melalui SLR |

## 2. Kompatibilitas Technology Stack

### 2.1 Desktop (.NET)
| Komponen | Versi diusulkan | Status | Catatan |
|---|---|---|---|
| .NET SDK | 10.0.x (LTS) | ✅ | Patch terbaru tercatat 10.0.15 (10 Nov 2026) |
| .NET MAUI | 10.0.x | ✅/⚠ | EOS 11 May 2027 → rencanakan migrasi ke MAUI 11 sebelum itu (perlu verifikasi rilis MAUI 11) |
| MudBlazor | 9.x | ✅ | Static rendering tidak didukung (tidak relevan untuk Hybrid) |
| EF Core | 10.x (SQLite provider) | ✅ ❓ | Verifikasi kompatibilitas Mac Catalyst/AOT-trim saat Phase 1 |
| WinUI 3 / Windows App SDK | via MAUI | ✅ | Unpackaged (EXE) atau MSIX |
| Mac Catalyst | min 15.0 | ⚠ | Build hanya di macOS dengan Xcode |

### 2.2 AI Engine (Python)
| Komponen | Usulan | Status | Catatan |
|---|---|---|---|
| Python | 3.12 (dipin) | ✅ ❓ | Pilih versi yang memiliki wheel untuk torch+faiss di semua target |
| PyTorch | 2.x terbaru (Win x64, macOS arm64) | ✅ | **Tidak** untuk macOS x64 (berhenti di 2.2.x) |
| Transformers / Sentence-Transformers | terbaru | ✅ | — |
| FAISS | faiss-cpu ≥1.13 | ✅ | GPU wheel tidak dirilis di PyPI |
| BM25 | `rank-bm25` atau `bm25s` | ✅ ❓ | Pilih saat Phase 1; cek lisensi |
| ~~PyMuPDF~~ → pypdfium2 + pdfminer.six | — | ✅ ❓ | Diganti (D9, ADR-0007) karena PyMuPDF AGPL; lisensi pengganti diverifikasi ulang Phase 1 |
| python-docx | — | ✅ | MIT |
| FastAPI + Uvicorn + Pydantic + HTTPX | — | ✅ | — |

> **Catatan penting PyMuPDF:** lisensi PyMuPDF adalah AGPL atau komersial (pengetahuan umum, verifikasi ulang di Phase 1). Jika CiteNalar dirilis dengan lisensi permisif (MIT/Apache), alternatif: `pypdfium2` (Apache-2.0/BSD) atau `pdfplumber`/`pdfminer.six` (MIT). Ini mengubah stack → butuh persetujuan.

### 2.3 Website
Astro + TypeScript + Tailwind + MDX → static output, host di GitHub Pages atau Cloudflare Pages. ✅ (tidak ada blocker; verifikasi versi Astro saat Phase 8).

## 3. Analisis Windows & macOS

| Target | MVP? | Alasan |
|---|---|---|
| Windows x64 | ✅ MVP | Mesin pengembang (ThinkPad T470, Windows 11) bisa build & uji langsung |
| Windows ARM64 | Ditunda | Known issue MAUI workload di win-arm64; tidak ada perangkat uji |
| macOS Apple Silicon (arm64) | ✅ MVP-build, uji tergantung akses Mac | Build via GitHub Actions `macos-15`/`macos-latest`; **tidak boleh dinyatakan "didukung" sebelum diuji di perangkat nyata** |
| macOS Intel (x64) | ❌ Tidak direkomendasikan | PyTorch berhenti di 2.2.x untuk x86_64; ekosistem conda men-deprecate osx-64; runner CI Intel terakhir berakhir ~2027 |

**Opsi macOS Intel (butuh keputusan D2):**
1. *Drop* — paling realistis.
2. *Runtime inference ONNX* — ekspor model ke ONNX dan jalankan dengan ONNX Runtime (bukan PyTorch) di produksi. Ketersediaan wheel ONNX Runtime macOS x86_64 **belum diverifikasi**. Mengubah stack → persetujuan.
3. *Pin PyTorch 2.2.2* — tidak direkomendasikan (usang, rentan konflik dependency Transformers terbaru).

## 4. Packaging Python AI Engine

| Opsi | Kelebihan | Kekurangan |
|---|---|---|
| A. python-build-standalone + venv relocatable (uv) dikemas di folder app | Transparan, mudah update paket, lisensi CPython jelas | Ukuran besar; perlu sign setiap `.dylib/.so` di macOS |
| B. PyInstaller one-dir | Matang, banyak contoh | Hook untuk torch/transformers rumit; notarization nested binary perlu perhatian |
| C. Nuitka | Performa | Build lama; kompleks dengan torch |
| D. AI Engine sebagai "runtime pack" terpisah yang diunduh saat first-run | Installer utama kecil | Perlu checksum + signature; first-run butuh internet |

**Rekomendasi:** A + D (ADR-0004): installer utama berisi .NET app + Python runtime minimal; paket AI (torch, transformers, faiss) dan model diunduh sebagai *runtime pack* bertanda tangan + SHA-256 saat first-run, dengan opsi offline installer "full" untuk lab kampus.

Proses: MAUI host → spawn `citenalar-engine` → engine memilih port bebas di 127.0.0.1, menulis `{port, token}` ke stdout handshake → MAUI menyimpan token di memori → health-check `/v1/health` → shutdown saat app ditutup (dan watchdog parent-PID di engine).

## 5. Lisensi Model AI (awal, verifikasi ulang di Phase 4)

| Fungsi | Kandidat | Lisensi | Ukuran (≈) | Catatan |
|---|---|---|---|---|
| NLI | MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli | MIT | 369 MB | 3 kelas; dilatih MNLI+FEVER+ANLI (umum, bukan domain sains) |
| NLI (lebih kuat) | MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli | ❓ | ±1.7 GB ❓ | Lebih lambat; cek lisensi model card |
| Embedding | sentence-transformers/all-MiniLM-L6-v2 | ❓ (umumnya Apache-2.0) | ±90 MB ❓ | Cek model card |
| Embedding sains | SPECTER2 / SciNCL | ❓ | ❓ | Cek lisensi & kebutuhan adapter |
| LLM lokal (opsional) | via Ollama | Per model | GB-an | Hanya untuk explanation/M4-M5; lisensi per model |

Aturan: model registry menyimpan `license`, `source_url`, `sha256`, `revision` (commit hash HF) — mendukung reproducibility & kepatuhan.

## 6. Kebutuhan Hardware

| Profil | Spesifikasi | Kemampuan |
|---|---|---|
| Mesin pengembang saat ini | ThinkPad T470, i7-7600U (2C/4T), 16 GB RAM, tanpa GPU diskrit, Windows 11 | Cukup untuk dev .NET + inferensi CPU model *base*; eksperimen besar (large NLI, LLM lokal) akan lambat. Tidak bisa build macOS |
| Minimum usulan (user) | 8 GB RAM, 5 GB disk, CPU 64-bit | **Estimasi** — harus dibenchmark |
| Rekomendasi usulan | 16–32 GB RAM, 20–50 GB disk, GPU opsional | Estimasi |

Benchmark aktual (Phase 4/7) menentukan angka resmi.

## 7. Biaya Distribusi & Operasional (estimasi; lihat 19 §6)

| Item | Biaya | Status |
|---|---|---|
| Domain citenalar.org | Harga registrar .org (bervariasi) | ❓ ketersediaan & merek |
| Hosting website | Tier gratis GitHub Pages / Cloudflare Pages | ❓ verifikasi kuota saat Phase 8 |
| Apple Developer Program | 99 USD/tahun (fee waiver hanya untuk nonprofit/institusi pendidikan terakreditasi/pemerintah) | ✅ |
| Windows code signing | Artifact Signing tidak tersedia (lokasi); alternatif: sertifikat OV/EV dari CA komersial, SignPath Foundation (OSS, verifikasi kelayakan), atau rilis unsigned dengan panduan SmartScreen seperti Celah | ❓ D3 |
| API akademik | Crossref, PubMed, S2, Scopus (non-commercial): gratis dengan batas; OpenAlex: kredit gratis 1 USD/hari per key | ✅ |
| CI (GitHub Actions) | Gratis untuk repo publik (verifikasi); repo privat: menit macOS dikenai pengali | ❓ D9 |

## 8. Kelayakan Riset (ringkas; detail di 14 & 16)

- **Masalah nyata & aktual:** studi skala besar 2026 memperkirakan >146.932 referensi halusinasi pada 2025 di arXiv/bioRxiv/SSRN/PMC; ICLR 2026 membuat antrean desk-reject >600 submisi terkait referensi fabrikasi.
- **Kompetisi literatur ketat:** CiteTracer (multi-agent, 12 kode taksonomi), HALLMARK (2.526 entri, 14 tipe), SciCiteVal (LREC 2026, label Correct/Incorrect/Unrelated), VeriCite-Liu (1.453 sitasi, 9 kategori error), RefVerifier (semi-otomatis untuk reviewer). → Klaim "framework pertama" **tidak boleh** dibuat.
- **Peluang kontribusi yang masih masuk akal (hipotesis, wajib divalidasi SLR):** (a) pipeline lokal berbasis model kecil (NLI) vs LLM-judge dari sisi akurasi-biaya-privasi; (b) abstention terkalibrasi dengan kelas Unverified/Insufficient Evidence; (c) ablation kontribusi provider multi-sumber; (d) kasus naskah berbahasa Indonesia yang mengutip sumber berbahasa Inggris (cross-lingual).
- **Skala dataset di Master Prompt (5.000–10.000 pasangan beranotasi, 2–3 anotator) berisiko tidak realistis** untuk tesis S2. Usulan: 800–1.500 pasangan beranotasi manusia + reuse benchmark publik (dengan lisensi yang sesuai). Lihat 15.

## Referensi

- .NET MAUI Support Policy — https://dotnet.microsoft.com/en-us/platform/support/policy/maui
- .NET Support Policy — https://dotnet.microsoft.com/Support/Policy
- dotnet/macios .NET 10 release notes — https://github.com/dotnet/macios/wiki/.NET-10-release-notes
- MAUI Known Issues (win-arm64) — https://www.github.com/dotnet/maui/wiki/Known-Issues
- MudBlazor (NuGet) — https://packages.nuget.org/packages/MudBlazor/
- PyTorch macOS x86 deprecation — https://dev-discuss.pytorch.org/t/pytorch-macos-x86-builds-deprecation-starting-january-2024/1690
- Anaconda Intel Mac deprecation — https://www.anaconda.com/?p=12221
- faiss-cpu (PyPI) — https://pypi.org/p/faiss-cpu
- Shipping Python apps (bundle size) — https://pydevtools.com/handbook/explanation/how-do-i-ship-a-python-application-to-end-users/
- DeBERTa-v3-base-mnli-fever-anli — https://huggingface.co/MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli
- Apple Developer enrollment — https://developer.apple.com/support/enrollment/jp/
- Artifact Signing quickstart (eligibility) — https://learn.microsoft.com/azure/artifact-signing/quickstart
- GitHub macOS 13 runner retirement — https://github.blog/changelog/2025-09-19-github-actions-macos-13-runner-image-is-closing-down/
- macos-15-intel last x86_64 image — https://core.trac.wordpress.org/ticket/64246
- LLM hallucinations in the wild — https://arxiv.org/pdf/2605.07723
- CiteTracer — https://arxiv.org/abs/2605.08583
