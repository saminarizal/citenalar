# CiteNalar — Laporan Phase 4 (Core AI Engine / HCV-RAG)

> Tanggal: 2026-12-05 · Commit: `bca9983` (4a), `f060a9e` (4b), `49182d1` (4c) · Repo: https://github.com/saminarizal/citenalar
> Status: **Engine HCV-RAG lengkap dan hijau di CI; model asli lulus di Windows & macOS.** Gate keluar Phase 4 ("M1/M2/M3/M6/M7 berjalan pada dev set") **belum terpenuhi penuh**: runner siap, tetapi dev set DS-SUPPORT belum ada (track riset D8). Belum ada angka eksperimen yang dilaporkan.

## 1. Completed Tasks
| Sub-tahap | Item | Hasil |
|---|---|---|
| 4a | Parsing PDF (pypdfium2; buang header/footer berulang, gabung kata terpenggal), DOCX (gaya heading), TXT/MD; deteksi bagian daftar pustaka; pemisah kalimat tahan "et al.", "dkk.", "Fig.", desimal | ✅ |
| 4a | Ekstraksi sitasi numerik & author-year (parentetik + naratif, "dkk."/"lihat"), parsing entri APA/IEEE/Vancouver, DOI terpotong baris, pemetaan `mapped/ambiguous/unmatched`, klaim + konteks | ✅ |
| 4a | Verifikasi metadata multi-sumber: lookup DOI paralel, pencarian judul fuzzy, field checks, severity, indikator I1/I2/I3/I6; `unknown` bila tak ada sumber menjawab | ✅ |
| 4a | Decision engine aturan R1–R8 (docs/14 §5) + abstensi; SUSPECTED_FABRICATED butuh ≥2 indikator (≥1 kuat) — AC CN-045 | ✅ |
| 4a | Penjelasan template ID/EN deterministik; API `/v1/documents/parse`, `/v1/verify/reference`; CLI `python -m app.cli` | ✅ |
| 4b | Manajemen model: registry berlisensi jelas, unduh atas permintaan pengguna, **revision dipin**, manifest commit + sha256, verifikasi integritas, CUDA→MPS→CPU | ✅ |
| 4b | Similarity semantik (MiniLM) & TF-IDF; evidence abstrak/dokumen pengguna dengan asal-usul; BM25 + ExactVectorIndex + RRF (tanpa FAISS, ADR-0011); NLI DeBERTa (label dari config) | ✅ |
| 4b | Pipeline satu implementasi untuk produk & Lab: M1, M2, M3, M6, M7 + ablasi retrieval; API `/v1/models*`, `/v1/verify/citation` | ✅ |
| 4c | Lab: validate (duplikat, label, kebocoran grup), snapshot provider bertanggal, run, tune (hanya val), metrik + bootstrap CI, McNemar + Holm, provenance run lengkap; adaptor SciFact; workflow manual `lab-scifact` | ✅ |

## 2. Test Results (bukti CI)
| Suite | Ubuntu | Windows | macOS arm64 |
|---|---|---|---|
| Engine pytest — 178 test (ruff + mypy strict bersih) | ✅ | ✅ | ✅ |
| Model asli (`ml models`): manifest/sha256, urutan skor NLI & embedding, pipeline M7 end-to-end | — | ✅ | ✅ |
| .NET + build MAUI (tidak berubah di fase ini) | ✅ | ✅ | ✅ |

**Model terpasang (diverifikasi CI):** `sentence-transformers/all-MiniLM-L6-v2@1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (apache-2.0), `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli@6f5cf0a2b59cabb106aca4c287eed12e357e90eb` (mit).

**Live (vertical slice M-A):** paper nyata (LeCun dkk. 2015) ditemukan tanpa indikator; referensi rekaan (DOI & judul fiktif, tahun 2031) → SUSPECTED_FABRICATED (I1+I3+I6). Lulus dari workspace pengembangan dan di CI live-providers.

**Waktu pipeline M7 di runner CI** (1 sitasi, 1 abstrak; *bukan benchmark*): NLI ≈ 1,9 detik (Windows, CPU) dan ≈ 0,65 detik (macOS arm64). Target docs/13 §6 belum diukur di T470.

Test pipeline memakai model palsu deterministik dan **teks sintetis** (bukan kutipan publikasi). Test model asli hanya memeriksa urutan relatif skor, bukan performa.

## 3. Temuan
- pdfium menggabungkan kata terpenggal dan menandainya U+FFFE — ditangani.
- DOI yang terpotong di akhir baris kehilangan tanda hubung bila diperlakukan sebagai pemenggalan kata — bug tertangkap test, diperbaiki.
- Bukti antar-sumber bisa saling bertentangan (abstrak mendukung, dokumen pengguna membantah). Aturan R6 memberi status dari skor maksimum; kini ditambah temuan `conflicting_evidence` agar pengguna meninjau.

## 3b. Hasil eksperimen pertama — DS-EXT (SciFact), *support-only*

> Run `lab-scifact` #47469145139 (2026-12-05, 02:43–04:31 UTC, runner macOS arm64 CPU, commit `ecc50bc`), `limit=0`. **Bukan dataset tesis.** SciFact hanya menguji *dukungan klaim terhadap abstrak* dengan metadata `provided` (tanpa DOI, tanpa pencarian sumber), sehingga verifikasi metadata dan deteksi fabrikasi — inti HCV-RAG — **tidak diuji di sini**. Pemetaan label: SUPPORT → supported, CONTRADICT → contradictory, tanpa anotasi → insufficient_evidence. Split: `claims_train` → val (tuning), `claims_dev` → test (sekali uji). Model: MiniLM `@1110a243`, DeBERTa NLI `@6f5cf0a2`.

| Metode (test, n=340) | Ambang hasil tuning di val | Macro-F1 [CI95 bootstrap] | Akurasi | Prediksi `insufficient_evidence` |
|---|---|---|---|---|
| M2 similarity | `similarity_threshold=0.0` | 0,193 [0,173–0,211] | 0,406 | 0 |
| M3 retrieval + similarity | `similarity_threshold=0.0` | 0,193 [0,173–0,211] | 0,406 | 0 |
| M6 NLI | `tau_entail=0.30, tau_contra=0.40` | 0,502 [0,462–0,539] | 0,671 | 0,515 |
| M7 retrieval + NLI | `tau_entail=0.55, tau_contra=0.85` | 0,518 [0,480–0,556] | 0,688 | 0,456 |

Uji berpasangan vs M2 (n=339, Holm untuk 3 perbandingan): M3 Δ=0,000 (identik); M6 Δ=+0,308 [0,263–0,354], McNemar b01/b10 = 145/56, p_Holm < 0,001; M7 Δ=+0,325 [0,282–0,366], b01/b10 = 149/54, p_Holm < 0,001.

**Cara membaca (jangan dilebihkan):**
- **M2/M3 runtuh menjadi "selalu supported".** Tuning memilih ambang 0, sehingga semua item diprediksi *supported*; akurasi 0,406 = proporsi *supported* di test. Similarity tidak bisa menghasilkan *contradictory*, dan pada data ini tidak ada ambang yang lebih baik daripada menebak kelas terbanyak. Ini konsisten dengan prinsip produk "similarity ≠ bukti", tetapi berarti M2/M3 di sini adalah baseline kelas-mayoritas, bukan pembanding yang kuat.
- **NLI (M6/M7) jauh di atas baseline** itu, signifikan secara statistik.
- **M7 vs M6 belum terbukti berbeda:** selisih 0,017 dengan CI yang tumpang tindih, dan tidak diuji langsung (perbandingan hanya terhadap M2). Klaim "retrieval menambah kinerja" tidak didukung oleh run ini.
- `insufficient_evidence` adalah kelas gold yang sah di sini (≈45–52% prediksi), sehingga "abstention rate" di log tidak sama dengan penolakan menjawab.
- Angka ini tidak dapat dibandingkan langsung dengan leaderboard SciFact (yang memakai seleksi abstrak + rasional dan metrik berbeda).

**Masalah yang ditemukan dari run ini:**
- Satu pasangan (klaim, dokumen) muncul dua kali di `claims_dev` sehingga metrik memakai n=340 sementara uji berpasangan memakai 339 ID unik. Importer kini membuang duplikat (commit setelah run ini); run berikutnya akan konsisten.
- Abstrak korpus yang sama dapat dikutip klaim di val dan test (klaim tetap terpisah sesuai split resmi). Karena tuning hanya memilih 1–2 ambang, dampaknya kecil, tetapi dicatat sebagai keterbatasan.
- Durasi ≈108 menit dari batas 150 menit (M6 val ≈31 menit, M7 val ≈46 menit di CPU). Run penuh berikutnya sebaiknya menaikkan batas waktu atau memakai `limit`.

## 4. Files Created / Modified (ringkas)
Engine: `document_processing`, `citation_extraction`, `metadata_verification`, `decision_engine`, `explainability`, `model_management`, `semantic_verification`, `evidence_retrieval`, `hybrid_retrieval`, `nli`, `pipeline`, `lab` (+ `scifact.py`, `__main__.py`), `api/v1/verification.py`, `cli.py`; test `test_document_processing`, `test_citation_extraction`, `test_verification`, `test_verification_api`, `test_pipeline`, `test_lab`, `ml/test_models`, live baru. CI: job `ml-tests`, workflow `lab-scifact`. Docs: 08, 13, 22, 23, 24 (baru), README, CHANGELOG. Dependensi: rapidfuzz (MIT); pypdfium2 & python-docx jadi inti; dev: reportlab, numpy.

## 5. Known Issues / Belum Dikerjakan
| ID | Masalah | Rencana |
|---|---|---|
| K14 | Evidence hanya abstrak + dokumen pengguna; full-text OA legal (PMC OA, `openAccessPdf`) belum | Sebelum eksperimen akhir (R29) |
| K15 | Belum ada job verifikasi dokumen (batch, progres, cancel) — saat ini per referensi/sitasi | Phase 5 (dibutuhkan UI) |
| K16 | Indikator I4 (penulis–venue–tahun) & I5 (registry venue/ISSN) belum; tercatat di `checks_not_implemented` | Setelah SLR taksonomi |
| K17 | Kalibrasi confidence (CN-048), M4/M5 (LLM, D7), penjelasan RAG, reranker belum | Phase 6a/6b |
| K18 | Model default berbahasa Inggris; klaim berbahasa Indonesia belum andal (R28) | Evaluasi DS-ID |
| K19 | Akurasi ekstraksi sitasi & parsing daftar pustaka belum diukur | Lab dengan dokumen beranotasi |
| K20 | Ambang `default-v0` masih placeholder; semua keluaran menandainya `provisional` | Tuning di val per dataset |

## 6. Decisions Made
- Severity metadata: *critical* = DOI milik karya lain, judul tak cocok, atau ≥2 field utama salah; *major* = satu dari DOI/tahun/penulis pertama; INVALID_METADATA hanya untuk *critical* (ambang dapat diubah di profil).
- SUSPECTED_FABRICATED: ≥2 indikator independen dengan minimal satu kuat (I1–I5); I6 heuristik saja tidak cukup.
- M1 memakai pemetaan eksplisit "valid → supported*" sebagai batas bawah (docs/16).
- Mode Lab *support-only* (`provided`) untuk benchmark tanpa DOI; selalu dilabeli.
- Parser dokumen menjadi dependensi inti; model tidak dibundel — diunduh pengguna pada revisi yang dipin.

## 7. Yang Dibutuhkan dari Anda
1. **Jalankan `lab-scifact`** (Actions → lab-scifact → Run workflow; `limit` 0, atau mis. 50 untuk uji cepat). Ini menghasilkan angka eksperimen nyata pertama (DS-EXT, support-only) dengan protokol val→tune→test; hasil diunggah sebagai artifact dan dicetak di log.
2. **Dev set DS-SUPPORT (D8)**: mulai pilot anotasi agar gate Phase 4 dapat dipenuhi dengan data tesis.
3. Spike T470 dan konfirmasi D13 (masih tertunda).

## 8. Next Phase
**Phase 5 — Desktop App:** halaman verifikasi dokumen (unggah → ekstraksi → tinjau/edit mapping → verifikasi batch dengan progres), evidence explorer, manajemen model (unduh/verifikasi), laporan & ekspor, workspace proyek. Prasyarat engine: job verifikasi dokumen (K15).
