# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) dan [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.12] - 2026-12-25 (rilis stabil)

Catatan rilis: `docs/release-notes/v0.1.12.md`.

### Added
- **Google Scholar lewat SerpApi** (opsional) sebagai sumber di Pencarian, dengan kunci API SerpApi Anda sendiri di menu API Akademik.
  - Kata kunci, frasa, `OR`, `-kata`, judul, penulis, jurnal, dan rentang tahun diterjemahkan ke sintaks Google Scholar.
  - Setiap 20 hasil memakai 1 pencarian kuota; satu kueri dibatasi 100 hasil. Sumber ini tidak pernah dicentang otomatis.
  - Test Connection memakai Account API SerpApi (tidak mengurangi kuota) dan menampilkan sisa pencarian.
  - Cuplikan Google tidak disimpan sebagai abstrak dan tidak dipakai sebagai bukti verifikasi. Penulis/jurnal yang terpotong diberi catatan.

## [0.1.11] - 2026-12-12 (rilis stabil)

Catatan rilis: `docs/release-notes/v0.1.11.md`.

### Added
- **Peringkat jurnal otomatis** di Pencarian, Rekomendasi sitasi, dan detail Verifikasi.
  - Label **Scopus Q1–Q4** diambil dari Scopus API dengan kunci Elsevier Anda. Kuartil dihitung dari persentil CiteScore tertinggi, dan nilai CiteScore ditautkan ke halaman Scopus. Bila kunci tidak mendapat data persentil, jurnal tetap ditandai "Scopus" (terindeks) tanpa kuartil.
  - Label **SINTA 1–6** dicek berdasarkan ISSN ke laman SINTA, hanya untuk jurnal yang menurut OpenAlex terbit di Indonesia atau yang negaranya tidak diketahui. Bila laman SINTA menolak akses, statusnya "tidak bisa dicek", bukan "tidak terakreditasi".
  - Jurnal yang dihentikan Scopus (masih tercatat dengan kuartil lama, mis. TELKOMNIKA, IJECE, IJEECS) diberi label **Scopus nonaktif** dan tidak ikut saringan Q1–Q4.
  - Hasil disimpan sementara di komputer: Scopus 60 hari, SINTA 30 hari.
  - Saringan baru: Q1–Q4, SINTA 1–6, dan Tanpa peringkat. Panduan portal baru: Peringkat jurnal.

## [0.1.10] - 2026-12-12 (rilis stabil)

Catatan rilis: `docs/release-notes/v0.1.10.md`.

### Added
- **Model AI tambahan (opsional)**, dipilih sesuai RAM perangkat. Dua model yang sekarang (all-MiniLM-L6-v2 dan DeBERTa-v3-base) tetap menjadi default. Di menu **Model AI** ada empat model tambahan: DeBERTa-v3-large (NLI bahasa Inggris, lebih teliti tetapi sekitar 3 kali lebih lambat), mDeBERTa-v3-base multibahasa (NLI untuk klaim berbahasa Indonesia), multilingual-e5-base dan BGE-M3 (embedding multibahasa). CiteNalar memakai paling banyak separuh RAM perangkat; model yang tidak muat bersama model aktif lain diberi tanda **RAM tidak cukup** dan tidak bisa diunduh. Setelah terpasang, tombol **Gunakan** mengaktifkannya; **Kembali ke default** mengembalikan pilihan. Klaim berbahasa Indonesia otomatis dinilai NLI multibahasa bila dipilih. Model yang tidak dipakai dilepas dari memori.
- Skor model embedding tambahan dipetakan ke skala MiniLM (dipelajari di Lab pada SciFact), sehingga ambang relevansi yang sama tetap bermakna.
- Lab: `run --nli-model/--embedding-model`, `embed-calibrate`, `footprint`, `translate-claims` (klaim SciFact diterjemahkan mesin ke bahasa Indonesia untuk uji lintas bahasa), workflow `lab-models`.

## [0.1.9] - 2026-12-08 (rilis stabil)

Catatan rilis: `docs/release-notes/v0.1.9.md`.

### Added
- **Arti status** yang mudah dipahami di semua tempat. Panel detail setiap hasil verifikasi dan setiap kandidat Rekomendasi kini punya kotak **Apa artinya?** (arti dalam bahasa sehari-hari, yang perlu dilakukan, tanda *bukan tuduhan* untuk status abstain, dan cara CiteNalar menilai beserta ambangnya). Tombol **Arti status** di atas daftar hasil dan di Rekomendasi membuka panduan semua status, dikelompokkan: aman dipakai, perlu diperbaiki, perlu dicek manual. Laporan verifikasi (HTML/PDF) mendapat bagian "Arti status" untuk status yang muncul. Halaman portal Arti status ditulis ulang dengan teks yang sama, termasuk arti status untuk kandidat Rekomendasi dan contoh *Sitasi tidak relevan*. Label dan tooltip status di aplikasi kini berasal dari satu sumber (`StatusGuide`).

## [0.1.8] - 2026-12-07 (rilis stabil)

Catatan rilis: `docs/release-notes/v0.1.8.md`.

### Changed
- Kembali ke **satu installer lengkap per sistem operasi** (`CiteNalar-win-x64.exe`, `CiteNalar-macos-arm64.dmg`), yang selalu membawa komponen AI lokal. Pembagian installer standar, installer offline, dan arsip komponen AI dari 0.1.7 dihapus karena membingungkan; installer Windows juga tidak lagi menawarkan tipe Lengkap/Ringkas. Optimasi ukuran 0.1.7 tetap berlaku (installer Windows sekitar 228 MB, sebelumnya 370 MB di 0.1.6).
- Model AI: panel Komponen AI lokal menampilkan "Terpasang bersama aplikasi"; bila komponen hilang, panel mengarahkan untuk memasang ulang dari halaman Unduh.

## [0.1.7] - 2026-12-07 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.7.md`.

### Changed
- Installer lebih kecil tanpa mengurangi fungsi. Installer standar Windows kini sekitar 87 MB (sebelumnya 370 MB) dan DMG macOS sekitar 99 MB (sebelumnya 694 MB) karena komponen AI lokal (PyTorch, Transformers) diunduh dari menu **Model AI** saat dibutuhkan: berkas diambil dari halaman rilis GitHub dan hanya dipasang bila SHA-256-nya sama dengan sidik jari yang tertanam di aplikasi; bisa juga **Impor berkas** dari disk. Installer offline (`-offline`) tetap tersedia dengan komponen AI di dalamnya. Paket engine membuang berkas yang tidak dipakai saat berjalan (folder uji pustaka, header C++ dan `.lib` PyTorch), installer memakai kompresi padat (DMG macOS: LZMA), dan runtime AI bawaan Windows App SDK (ONNX Runtime, DirectML) yang tidak dipakai CiteNalar dibuang. Komponen AI yang diunduh hanya dipakai engine bila sidik jari paketnya cocok, jadi pembaruan aplikasi tanpa perubahan paket ML tidak memaksa unduh ulang. Artefak build uji dipecah per berkas (installer, offline, komponen AI, checksum).
- Menu **Dokumen** digabung ke **Verifikasi sitasi**. Langkah pertama kini menampilkan naskah proyek sebagai kartu atau daftar (format, ukuran, tanggal impor, status verifikasi terakhir dengan bilah status), dengan pencarian nama, **Impor dokumen** langsung di halaman (dokumen baru otomatis terpilih), menu ⋮ untuk **Lihat riwayat verifikasi** dan **Hapus dari proyek** (dialog menjelaskan bahwa berkas asli dan riwayat verifikasi tetap ada), panel **Kesiapan** (AI Engine, model pemeriksa, sumber akademik, kunci API yang belum diisi), serta tampilan baru untuk proyek tanpa dokumen dan tanpa proyek aktif. Dashboard, Proyek riset, command palette, dan alamat lama `/documents` kini mengarah ke Verifikasi sitasi.
- Rekomendasi sitasi: kotak klaim membesar mengikuti teks, dan panel **Cek klaim** di bawah tombol cari menilai klaim saat diketik (panjang, satu gagasan, kata mutlak, kueri bahasa Inggris untuk klaim berbahasa Indonesia).
- Buat paragraf: klaim hanya dipakai sebagai konteks; kalimat yang ditolak ditulis ulang satu kali dan diperiksa lagi dengan ambang yang sama; paragraf bahasa Indonesia ditulis dan diperiksa dalam bahasa Inggris lalu diterjemahkan; peringatan bila kandidat terpilih belum berstatus Didukung; bila tidak ada parafrase yang lolos, ditampilkan penyebab, langkah berikutnya, dan **paragraf kutipan** tanpa AI.

## [0.1.6] - 2026-12-06 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.6.md`.

### Added
- Rekomendasi sitasi: **Buat paragraf** (eksperimen). Centang hingga 5 kandidat yang sudah dinilai dan tidak ditarik; LLM lokal (Ollama) menulis paragraf hanya dari kalimat bukti kandidat itu, dengan sitasi pendek dari metadata (mis. "Dai & Wang, 2023"; sitasi kembar diberi akhiran a/b). Hasil berupa paragraf berlabel draf AI dan jejak sumber per kalimat, dengan tombol Salin paragraf.
- Parafrase berjejak: status baru **Sintesis: periksa** untuk kalimat yang menyebut beberapa sumber ketika tidak ada satu kalimat sumber pun yang mendukungnya sendirian, padahal gabungannya mendukung (kesimpulan atau gabungan buatan LLM, mis. "Therefore … more effective than …" pada uji T470). Kalimat ini tidak masuk paragraf kecuali penulis mencentang "Sertakan".

### Changed
- Rekomendasi sitasi berjalan di latar belakang: pencarian, penilaian kandidat, dan pembuatan paragraf tidak lagi berhenti ketika pengguna pindah menu. Saat halaman dibuka lagi, isian, progres, hasil, kandidat terpilih, dan paragraf dipulihkan. Bilah status menampilkan progres (mis. "menilai 5/15 · 1:20") dengan tautan kembali, dan notifikasi muncul saat selesai, dibatalkan, atau gagal. Hasil hanya disimpan selama aplikasi terbuka.

## [0.1.5] - 2026-12-06 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.5.md`.

### Fixed
- Parafrase berjejak: model kecil (qwen2.5:3b di ThinkPad T470) menjawab daftar kalimat kosong. Format jawaban kini mewajibkan 2 sampai N kalimat, masing-masing dengan teks dan minimal satu id sumber; instruksi memuat contoh bentuk JSON; bila jawaban tetap kosong, satu percobaan ulang dengan peringatan (jumlah percobaan dilaporkan).
- Parafrase berjejak: kalimat memakai orang ketiga; kalimat yang masih memakai "we/our/kami" dari penulis sumber diberi catatan.
- Lab: kalibrator Platt divergen pada skor NLI yang jenuh (keluaran hanya 0 atau 1). Skor kini dipotong sebelum logit, regularisasi L2 untuk kedua parameter, dan langkah Newton diredam.

## [0.1.4] - 2026-12-06 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.4.md`.

### Added
- Eksperimen parafrase berjejak (LLM lokal lewat Ollama di komputer ini, hanya alamat loopback): engine membuat paragraf dari kalimat sumber bernomor, lalu memeriksa ulang setiap kalimat (sumber yang disebut, dukungan NLI, kemiripan kata dengan sumber, sumber yang paling mirip). Sitasi dibuat dari metadata, bukan dari LLM; hanya kalimat yang didukung yang masuk paragraf. Di Model AI ada panel "LLM lokal (Ollama)" untuk menguji kecepatan dan kualitas di perangkat dengan contoh sintetis. Endpoint `GET /v1/llm/status`, `POST /v1/paraphrase`, `POST /v1/llm/benchmark`.
- Zotero (Web API, API key pribadi): di Pustaka referensi, tombol "Zotero" membuka panel untuk mengimpor seluruh pustaka atau satu koleksi Zotero ke pustaka proyek (duplikat digabung per DOI, koleksi ikut), dan mengirim publikasi yang sedang tampil ke Zotero (yang DOI atau judulnya sudah ada tidak dibuat lagi; item baru diberi tag "CiteNalar"). Key hanya di penyimpanan aman OS. Endpoint engine `/v1/zotero/{key,collections,import,export}`.
- Naskah berkomentar: di Laporan riset, format "Naskah + komentar" membuat salinan naskah Word (.docx) dengan komentar Word tepat di setiap penanda sitasi yang perlu ditinjau (status, penjelasan, retraksi, dan saran), ditambah satu komentar ringkasan di awal. Naskah asli tidak diubah; klaim yang tidak ditemukan dilaporkan, tidak ditempel di tempat lain. Endpoint engine `POST /v1/documents/annotate`.
- Cek retraksi: setiap publikasi di Pencarian akademik, Verifikasi sitasi, dan Rekomendasi sitasi dicek ke Crossref (`updated-by`, termasuk data Retraction Watch). Karya yang ditarik diberi tanda "Ditarik" dan penjelasan dengan tautan pemberitahuan; expression of concern dan koreksi juga ditandai. Di rekomendasi, karya yang ditarik selalu diurutkan paling bawah. Status verifikasi tidak berubah; retraksi dilaporkan sebagai temuan tersendiri.
- Lab: metrik kalibrasi (ECE, Brier, diagram reliabilitas), kalibrator Platt dan isotonik yang di-fit di split val, serta kurva risiko–cakupan dan AURC (`lab calibrate`, `lab calibration-eval`); dijalankan otomatis di workflow `lab-scifact`.

### Changed
- Website: halaman Fitur, beranda, menu, Privasi, FAQ, Kebutuhan sistem, dan panduan verifikasi memuat fitur baru (termasuk Rekomendasi sitasi yang sebelumnya belum tercantum); jumlah unduhan diberi keterangan "semua versi".

## [0.1.3] - 2026-12-06 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.3.md`.

### Changed
- Rekomendasi sitasi: progres penilaian menyebut rentang kandidat yang sedang dinilai ("Menilai kandidat 1–5 dari 15, berjalan 0:42"), bilah progres bergerak selama satu kelompok dinilai, jam total berjalan, dan catatan bila satu kelompok lebih dari 20 detik.

### Fixed
- Status bar menampilkan versi aplikasi dari assembly; sebelumnya build Windows unpackaged menampilkan "0.1.0.0" dari `Package.appxmanifest`. Versi manifest kini ikut dinaikkan dan diperiksa saat rilis.

## [0.1.2] - 2026-12-06 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.2.md`.

### Changed
- Rekomendasi sitasi: hasil bertahap lewat job (`POST/GET/DELETE /v1/recommend/jobs`), NLI dinilai per batch lintas kandidat, pemuatan model di thread terpisah dengan kunci, warm-up model saat halaman dibuka (`POST /v1/models/warmup`), waktu per tahap ditampilkan.
- Website: jumlah unduhan installer per berkas dan total (dari GitHub Releases saat situs dibangun) di halaman Unduh dan beranda.

### Fixed
- Versi assembly Desktop (`Directory.Build.props`) kini mengikuti versi rilis.

## [0.1.1] - 2026-12-06 (pra-rilis)

Catatan rilis: `docs/release-notes/v0.1.1.md`.

### Added
- Rekomendasi sitasi: cari publikasi nyata yang abstraknya mendukung sebuah klaim (pencarian multi-sumber + penilaian retrieval/NLI); halaman Desktop `/recommend`, tombol "Cari sitasi pengganti" di hasil verifikasi, simpan ke pustaka; endpoint engine `POST /v1/recommend`.

## [0.1.0] - 2026-12-06 (pra-rilis)

Pra-rilis pertama aplikasi desktop untuk Windows x64 dan macOS Apple Silicon. Installer belum ditandatangani. Catatan rilis: `docs/release-notes/v0.1.0.md`.

### Added
- Menu tambahan Desktop (docs/28 §7): Evidence explorer, Analitik sitasi, Laporan riset (HTML/CSV/DOCX), Pustaka referensi per proyek (dedup DOI, koleksi/tag/catatan, impor BibTeX/RIS/CSV, ekspor BibTeX/RIS/CSL-JSON), Analitik bibliometrik dari pustaka, Profil penulis (OpenAlex + Semantic Scholar, digabung hanya lewat ORCID); verifikasi berjalan di latar belakang; endpoint engine `GET /v1/authors/search` dan `GET /v1/authors/{provider}/{id}/works`; migrasi app.db v4 (`library_items`).
- Redesign UI/UX desktop (docs/27, docs/28): design tokens terang/gelap dengan cek kontras WCAG otomatis, font dibundel (OFL), shell baru (sidebar ringkas yang diingat, header dengan breadcrumb/pemilih workspace/status internet dan engine/notifikasi lokal/tema, status bar, command palette Ctrl/⌘ K), Dashboard berbasis data nyata (distribusi integritas sitasi per hasil terakhir tiap dokumen, ringkasan, proyek terbaru, timeline aktivitas, status sumber akademik), pencarian dan verifikasi tiga panel yang lebarnya bisa diatur, halaman Pengaturan dan Log aktivitas; endpoint engine `GET /v1/system/process`.

- Phase 8: website Astro dwibahasa (beranda, fitur, cara kerja, unduh, instalasi, kebutuhan sistem, dokumentasi, sumber akademik, riset, FAQ, privasi, lisensi, tentang, kontak, changelog); download center membaca GitHub Releases saat build; cek tautan + Lighthouse di CI. Belum dipublikasikan.
- Phase 7: runtime AI Engine terbundel (CPython standalone + core pack + ML pack terpisah), installer Windows x64 (Inno Setup, per-pengguna) dan DMG macOS arm64 (ad-hoc) — build pengembangan, belum ditandatangani; Desktop otomatis memakai engine terbundel.
- Phase 6a: perangkat DS-META (`fetch-crossref-sample`, `build-meta`, metrik metadata), tuning kebijakan M1, workflow `lab-meta` untuk evaluasi provider; perangkat anotasi DS-SUPPORT (`candidates`, `annotate-export`, `agreement`, `adjudicate`) dan guideline anotasi v0.1; perbandingan langsung M7 vs M6 di `lab-scifact`.
- Phase 5: Desktop — halaman Proyek, Dokumen (impor PDF/DOCX/TXT/MD ke folder data engine, dedup sha256), Verifikasi 5 langkah (ekstraksi → tinjau pemetaan & koreksi referensi → konfigurasi metode/sumber → job dengan progres & batal → hasil + panel bukti), Riwayat verifikasi (bukti ditinjau ulang offline), ekspor laporan HTML/CSV/JSON, halaman Model AI; dashboard dengan angka nyata; engine: job `/v1/verify`, laporan, hapus model; migrasi app.db v3.
- Phase 0: dokumentasi perencanaan (SRS, arsitektur, 10 ADR, rencana riset) di `docs/`.
- Phase 4: Core AI Engine — parsing PDF/DOCX/TXT/MD, ekstraksi sitasi & daftar pustaka, verifikasi metadata multi-sumber dengan indikator fabrikasi, decision engine dengan abstensi, penjelasan template, manajemen model (revision dipin), similarity semantik, retrieval hibrida BM25+dense+RRF, NLI DeBERTa, pipeline M1/M2/M3/M6/M7, Experiment Lab (snapshot, tuning di val, metrik + CI, McNemar/Holm, adaptor SciFact); CLI `app.cli` dan `app.lab`.
- Phase 3: pencarian terpadu multi-sumber — translator query boolean per provider dengan peringatan degradasi, orkestrator paralel (status per sumber, hasil parsial, batal, batas waktu), deduplikasi dengan provenance dan penanda kemungkinan duplikat, cache engine.db, riwayat pencarian di app.db, bibliometrik dasar (h/g/i10) dari satu sumber sitasi; halaman Pencarian dan Riwayat.
- Phase 2: provider Crossref, OpenAlex, PubMed, Semantic Scholar, Scopus (rate limit, retry, circuit breaker, log permintaan teredaksi); Google Scholar via browser + impor; impor BibTeX/RIS/CSV/CSL-JSON; halaman API Akademik (SecureStorage) dan Pencarian (pratinjau); live test provider terjadwal.
- Phase 1: struktur monorepo, lisensi Apache-2.0, skeleton AI Engine (FastAPI, handshake + token loopback), solution .NET 10 (Clean Architecture + MAUI Blazor Hybrid + MudBlazor), skeleton website Astro, design tokens, workflow CI.

### Changed
- Website: tampilan baru sesuai desain kanvas (menu dengan panel Fitur, beranda dengan contoh naskah beranotasi, halaman Fitur terstruktur per grup menu termasuk menu baru, halaman Unduh); huruf Plus Jakarta Sans + Source Serif 4 dibundel, Inter dihapus; mode gelap dan EN tetap.
- Tagline menjadi *Discover. Verify. Reason.*
- Warna status: *Diduga fabrikasi* ungu, *Sitasi tidak relevan* indigo; dua status abstain tetap abu-abu.
- Navigasi Desktop dikelompokkan (Temukan, Workspace, Verifikasi, Sistem); warna status di laporan HTML mengikuti design tokens.
- Halaman "Pencarian (pratinjau)" diganti halaman Pencarian terpadu; logging engine memakai LoggerMessage; versi paket .NET dikunci dengan packages.lock.json.
- Nama produk: VeriCite → **CiteNalar** (ADR-0009).


### Fixed
- Kartu AI Engine di Dashboard kosong bila engine sudah berjalan sebelum halaman dibuka.