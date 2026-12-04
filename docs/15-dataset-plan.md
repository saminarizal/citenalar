# 15 — Dataset Engineering Plan

> Status: Draft Phase 0 · Target Master Prompt (10.000–50.000 metadata; 1.000–5.000 full-text; 5.000–10.000 pasangan beranotasi; 2–3 anotator) diperlakukan sebagai **usulan awal** dan disesuaikan di bawah.

## 1. Komponen Dataset

| ID | Dataset | Tujuan | Sumber | Ukuran usulan (S2) |
|---|---|---|---|---|
| DS-META | Referensi + label existence/metadata | Evaluasi S2 (existence, metadata, fabrication) | Referensi nyata (Crossref/OpenAlex snapshot) + perturbasi sintetis + benchmark publik (HALLMARK, CiteTracer bila lisensi mengizinkan) | 3.000–10.000 entri (mudah diskalakan karena label semi-otomatis + audit sampel) |
| DS-SUPPORT | Pasangan klaim-sitasi ↔ evidence + label dukungan | Evaluasi S3–S7 | Kalimat bersitasi dari artikel OA (PMC OA, arXiv berlisensi terbuka) + abstrak/full-text OA yang dikutip | **800–1.500 pasangan beranotasi manusia** (realistis untuk 2 anotator) |
| DS-EXT | Benchmark eksternal | Generalisasi & pembanding | SciFact (CC BY-NC 2.0), SciCiteVal, VeriCite-Liu (cek lisensi) | sesuai rilis |
| DS-ID | Subset cross-lingual (opsional, N4) | Klaim berbahasa Indonesia | Artikel jurnal Indonesia OA (mis. dengan lisensi CC) | 200–400 pasangan |

## 2. Skema Field (sesuai Master Prompt §34 + tambahan)
`citation_id, document_id, claim_text, citation_context, reference_raw, reference_title, authors, publication_year, doi, venue, abstract, evidence_text, evidence_location, evidence_source_type, metadata_valid, metadata_error_fields, semantic_score, nli_label, hallucination_type, ground_truth, error_origin (natural|synthetic), annotation_source, annotator_ids, agreement_flag, split, source_group, license, dataset_version`

## 3. Pipeline
1. **Collection** — artikel OA (lisensi dicatat per dokumen); referensi via snapshot/API.
2. **Cleaning & normalization** — DOI lowercase, Unicode NFKC, judul ter-normalisasi.
3. **Deduplication** — DOI, lalu judul+tahun+penulis pertama.
4. **Claim & citation extraction** — pipeline S1 + koreksi manual pada subset.
5. **Evidence extraction** — abstrak/full-text OA → chunk.
6. **Perturbation (sintetis)** — untuk DS-META: ubah tahun, penulis, venue, DOI, judul; buat referensi fiktif terkontrol. Untuk DS-SUPPORT: pasangkan klaim dengan referensi salah (irrelevant), negasi/angka diubah (contradiction) — **ditandai `error_origin=synthetic`** dan dilaporkan terpisah.
7. **Labeling** — dua anotator independen per item (DS-SUPPORT); adjudikasi oleh anotator ketiga/pembimbing.
8. **Human validation** — audit acak ≥10% label semi-otomatis DS-META.
9. **Splitting** — grouped split berdasarkan **dokumen sumber & publikasi yang dikutip** (anti leakage); train/val/test = 60/20/20 atau val/test saja bila tanpa fine-tuning.
10. **Versioning** — DVC atau hash manifest; `dataset_version` semver.
11. **Documentation** — Datasheet for Datasets + annotation guideline + laporan agreement.

## 4. Label Space
- Existence/metadata: `valid`, `invalid_doi`, `incorrect_title`, `incorrect_author`, `incorrect_year`, `incorrect_venue`, `fabricated`, `unresolvable`.
- Support: `supported`, `unsupported`, `contradictory`, `irrelevant`, `insufficient_evidence`.
- Pemetaan ke 8 status produk didefinisikan di guideline; pemetaan ke taksonomi HALLMARK/CiteTracer/VeriCite-Liu ditambahkan untuk komparabilitas.

## 5. Annotation Guideline (outline)
1. Tujuan & definisi tiap label, dengan contoh positif/negatif.
2. Aturan scope evidence (abstrak saja vs full-text).
3. Kasus sulit: klaim majemuk, angka/satuan, kondisi eksperimen, hedging ("may"), sitasi latar belakang.
4. Prosedur ketidakpastian → `insufficient_evidence`.
5. Alat anotasi (mis. Label Studio lokal / spreadsheet terkontrol).
6. Pilot 50 item → hitung Cohen's κ → revisi guideline → anotasi penuh. Target κ ≥ 0,6 (substantial) sebagai ambang kelayakan; dilaporkan apa adanya.

## 6. Aturan Integritas
- Model yang diuji **tidak** dipakai sebagai satu-satunya penentu ground truth.
- Kesalahan alami dan sintetis dilaporkan terpisah.
- Data berlisensi non-komersial (SciFact) hanya untuk riset; tidak dibundel di installer.
- Scopus-derived data tidak dipublikasikan mentah.
- Dataset rilis publik hanya berisi teks berlisensi terbuka + ID/DOI untuk sisanya.

## 7. Risiko
| Risiko | Mitigasi |
|---|---|
| Anotator kurang/terlambat | Ukuran 800–1.500; pilot awal; jadwal |
| Kelas tidak seimbang (contradictory jarang) | Stratified sampling + augmentasi sintetis terlabel |
| Lisensi benchmark eksternal tidak jelas | Kontak penulis; gunakan hanya untuk evaluasi lokal |
| Kebocoran (paper sama di train & test) | Grouped split |
