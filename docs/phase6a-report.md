# CiteNalar — Laporan Phase 6a (Perangkat Riset & Run DS-META Pertama)

> Tanggal: 2026-12-05 · Commit kode: `83efcbe`, `ab8f030` (+ diagnostik setelahnya) · Run: `lab-meta` #47522262540 (ubuntu-latest, 12:56–14:11 UTC)
> Status: **Perangkat riset Phase 6a selesai dan hijau di CI. Run DS-META pertama berhasil.** Angkanya **pendahuluan**: datasetnya belum dibekukan di repo (lihat §5 K28), dan ada temuan pengukuran yang masih diselidiki (§4).

## 1. Completed Tasks
| Item | Hasil |
|---|---|
| Builder DS-META: sampel acak karya jurnal nyata dari Crossref (2000–2024), lalu per karya dibuat 1 referensi valid + 1 perturbasi terkontrol (judul/penulis/tahun/venue/DOI) + referensi fiktif tiap 5 karya. DOI rekaan dipastikan **tidak** terdaftar di Crossref. Split val/test per karya. | ✅ |
| Metrik subtugas metadata (dilaporkan terpisah dari macro-F1 8 status): deteksi field per jenis kesalahan, false positive pada referensi valid, deteksi fabrikasi, coverage | ✅ |
| Tuning kebijakan M1 di val: `invalid_metadata_min_severity` × `fabrication_min_indicators` ∈ {2,3} (CN-045 tetap dihormati) | ✅ |
| Workflow `lab-meta`: snapshot per konfigurasi provider → M1 val → tune → test (kebijakan default & hasil tuning) → uji berpasangan antar konfigurasi. Hanya keluaran sumber CC0 yang diunggah utuh. | ✅ |
| Perangkat anotasi DS-SUPPORT: `candidates` (dari artikel OA, lingkup abstrak), `annotate-export` (CSV buta per anotator), `agreement` (κ Cohen + CI95 bootstrap, α Krippendorff nominal — dicocokkan dengan paket referensi), `adjudicate` | ✅ |
| Guideline anotasi v0.1 (docs/25) dengan contoh sintetis; datasheet DS-META; panduan Lab §6–7 | ✅ |
| `lab-scifact` kini menguji M7 vs M6 secara langsung | ✅ (belum dijalankan ulang) |

## 2. Test Results (bukti CI)
- Engine pytest: semua lulus di Ubuntu/Windows/macOS, termasuk 6 tes DS-META dan 7 tes anotasi baru. ruff + mypy strict bersih.
- Semua tes memakai data **sintetis** dan hanya menguji mekanika.

## 3. Hasil run DS-META pertama (pendahuluan)

**Dataset run ini:** 250 karya seed → 550 item: 250 valid (natural), 50 per jenis perturbasi (synthetic), dan 50 fiktif (synthetic). Split: val 267, test 283. Tidak ada kebocoran grup. sha256 seed `608c5a61…7725`, sha256 dataset `b9d38d7e…316e`.

**Hasil test (n=283).** Metode M1 (metadata saja). Kebijakan *tuned* dipilih di val per konfigurasi.

| Konfigurasi | Kebijakan | Macro-F1 [CI95] | Akurasi | FPR valid | Deteksi fabrikasi | Ditemukan (snapshot, dari 550) |
|---|---|---|---|---|---|---|
| Crossref | default | 0,280 [0,248–0,310] | 0,565 | 0,000 | 0,000 | 480 |
| Crossref | tuned (*minor*) | 0,477 [0,464–0,488] | 0,859 | 0,054 | 0,000 | |
| OpenAlex | default | 0,272 [0,242–0,301] | 0,544 | 0,046 | 0,000 | 476 |
| OpenAlex | tuned (*minor*) | 0,444 [0,423–0,462] | 0,795 | 0,185 | 0,000 | |
| Semantic Scholar | default | 0,257 [0,227–0,286] | 0,519 | 0,054 | 0,000 | 460 |
| Semantic Scholar | tuned (*minor*) | 0,427 [0,406–0,446] | 0,749 | 0,223 | 0,000 | |
| PubMed | default | 0,115 [0,088–0,144] | 0,145 | 0,731 | 0,000 | 134 |
| PubMed | tuned (*minor*) | 0,179 [0,146–0,210] | 0,205 | 0,769 | 0,000 | |
| Scopus | default | 0,220 [0,190–0,251] | 0,375 | 0,354 | 0,000 | 330 |
| Scopus | tuned (*major*) | 0,349 [0,321–0,374] | 0,541 | 0,385 | 0,000 | |
| **Gabungan 5 sumber** | default | 0,483 [0,434–0,528] | 0,633 | **0,000** | **0,783** | 494 |
| **Gabungan 5 sumber** | tuned (*minor*) | **0,688 [0,648–0,719]** | **0,947** | 0,054 | 0,783 | |

Keterangan kolom:
- **FPR valid:** proporsi referensi valid yang diberi status selain *supported*, misalnya *unverified* karena tidak ditemukan.
- **Kebijakan tuned:** kesalahan metadata dengan tingkat berapa yang sudah dianggap INVALID_METADATA.

**Uji berpasangan terhadap Crossref** (test, kebijakan tuned masing-masing; McNemar + Holm, 5 perbandingan):

| Konfigurasi | Δ macro-F1 [CI95] | p_Holm |
|---|---|---|
| Gabungan | +0,212 [0,174–0,238] | < 0,001 |
| OpenAlex | −0,032 [−0,056–−0,013] | 0,006 |
| S2 | −0,049 [−0,074–−0,028] | < 0,001 |
| Scopus | −0,127 [−0,158–−0,100] | < 0,001 |
| PubMed | −0,298 [−0,331–−0,266] | < 0,001 |

**Deteksi per jenis kesalahan:** proporsi item yang field-nya ditandai *mismatch*, test, kebijakan default.

| Jenis | Crossref | OpenAlex | S2 | PubMed | Scopus | Gabungan |
|---|---|---|---|---|---|---|
| judul salah (n=27) | 0,89 | 0,85 | 0,63 | 0,22 | 0,48 | 0,89 |
| penulis pertama salah (n=28) | 1,00 | 1,00 | 1,00 | 0,32 | 0,75 | 1,00 |
| tahun salah (n=27) | 1,00 | 1,00 | 0,96 | 0,22 | 0,85 | 1,00 |
| venue salah (n=25) | 1,00 | 0,96 | 0,84 | 0,28 | 0,56 | 1,00 |
| DOI salah (n=23) | 0,74 | 0,74 | 0,87 | 0,13 | 0,70 | 1,00 |

## 4. Cara membaca (dan apa yang belum boleh disimpulkan)
- **Satu sumber tidak bisa mendeteksi fabrikasi, dan ini memang sesuai desain.** Absensi baru dihitung sebagai indikator bila ≥2 sumber menjawab (`min_answering_for_absence=2`). Karena itu deteksi fabrikasi 0 di semua konfigurasi tunggal dan 78% di gabungan. Ini mendukung argumen RQ5 bahwa multi-sumber diperlukan. Angka ini konsekuensi aturan keputusan, bukan hanya kualitas provider.
- **Fabrikasi yang lolos di gabungan (5/23) semuanya berstatus UNVERIFIED, bukan SUPPORTED.** Kemungkinan besar ini referensi fiktif tanpa DOI: hanya indikator I3 yang menyala, sementara CN-045 butuh ≥2 indikator. Belum diverifikasi per item.
- **Ada tuduhan fabrikasi yang keliru.** Di gabungan (default), 3 dari 27 referensi nyata dengan judul rusak diberi status SUSPECTED_FABRICATED (DOI-nya benar). Ini kesalahan serius bagi pengguna dan masuk analisis galat.
- **Kebijakan hasil tuning menukar presisi dengan recall.** Memilih *minor* menaikkan macro-F1 dan akurasi, tetapi juga FPR pada referensi valid (Crossref 0 → 5,4%; OpenAlex 4,6 → 18,5%; S2 5,4 → 22,3%). Untuk produk, kebijakan default (*critical*) lebih aman. Pilihan ini perlu diputuskan, bukan diambil otomatis dari tuning.
- **Temuan pengukuran yang masih diselidiki.** 7 dari 130 referensi valid (5,4%) punya field *mismatch*, bahkan dengan Crossref sendiri. Seharusnya rekaman Crossref cocok dengan dirinya sendiri. Dugaan: perbedaan normalisasi antara builder seed dan provider, misalnya penulis korporat sebagai penulis pertama atau entitas HTML pada nama venue. Ini perlu dicek per item (lihat §5 K28) sebelum angka FPR dipakai di tesis.
- **PubMed** hanya mencakup biomedis, jadi coverage-nya rendah pada sampel lintas disiplin. Itu wajar dan tidak berarti PubMed buruk.
- **Scopus** menemukan 330 dari 550 item. Data mentah Scopus sengaja tidak disimpan (lisensi), jadi run ini tidak bisa membedakan "memang tidak terindeks" dari "kueri kurang cocok".
- **Kolom `coverage` di metrics.json** berarti "ada sumber yang menjawab" (termasuk menjawab *tidak ditemukan*), bukan "ditemukan". Itu sebabnya PubMed tercatat 1,0. Kolom "Ditemukan" di tabel §3 lebih informatif.
- Semua item rusak dan fiktif adalah **sintetis**. Generalisasi ke kesalahan sitasi alami (termasuk keluaran LLM) belum teruji.

## 5. Known Issues / Belum Dikerjakan
| ID | Masalah | Rencana |
|---|---|---|
| K28 | Seed dan dataset run ini belum dibekukan di repo: artifact tidak bisa diunduh dari workspace pengembangan. Diagnosis 7 *mismatch* pada referensi valid juga butuh data ini. | Anda mengunduh artifact `lab-meta-runs` dari run #47522262540 dan melampirkannya. Saya bekukan ke `datasets/ds-meta/` dan cek per item. |
| K29 | Tuduhan fabrikasi pada referensi nyata berjudul rusak (3/27) | Analisis galat → pertimbangkan I2 tidak dihitung "kuat" bila penulis dan tahun cocok |
| K30 | Fabrikasi tanpa DOI hanya memicu I3 | Bergantung pada I4/I5 (K16) atau I6 |
| K31 | `lab-meta` berikutnya akan menulis `errors-val.json` (kasus galat, khusus sumber CC0). Run ini belum punya. | Otomatis di run berikutnya |
| K14–K27 | Dari fase sebelumnya | Tetap |

## 6. Decisions Made
- DS-META di-commit ke repo sebagai pengecualian dari kebijakan `datasets/` (isinya metadata CC0 + perturbasi buatan sendiri), demi reprodusibilitas.
- Grid tuning M1 dimulai dari 2 indikator: profil hasil tuning tidak boleh melanggar CN-045.
- Keluaran S2, PubMed, Scopus, dan gabungan hanya diunggah sebagai metrik, tanpa metadata mentah.
- Lingkup pilot anotasi: **abstrak saja**. Guideline membedakan `unsupported` (abstrak membahas titiknya tetapi tidak cocok) dari `insufficient_evidence` (abstrak tidak membahasnya).

## 7. Yang Dibutuhkan dari Anda
1. **Unduh artifact** `lab-meta-runs` dari run [#47522262540](https://github.com/saminarizal/citenalar/actions/runs/47522262540), lalu lampirkan ZIP-nya di chat (K28).
2. **Pilot anotasi (D8):** pilih beberapa artikel OA berlisensi terbuka dari bidang tesis Anda, jalankan `candidates`, lalu isi 50 item bersama anotator kedua sesuai docs/25.
3. Putuskan kebijakan metadata produk: tetap *critical* (FPR rendah) atau *major*/*minor* (recall lebih tinggi).
4. SLR + PRISMA dan persetujuan novelty dari pembimbing (bagian tesis Anda), D13, dan spike T470 masih tertunda.

## 8. Next
Bekukan DS-META, lalu diagnosis K28/K29, lalu run ulang `lab-meta` dan `lab-scifact` (M7 vs M6). Paralel: pilot κ → guideline v0.2 → anotasi penuh DS-SUPPORT (Phase 6b).
