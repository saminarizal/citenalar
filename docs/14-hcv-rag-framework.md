# 14 — HCV-RAG Framework (Hybrid Citation Verification with Retrieval-Augmented Generation)

> Status: Draft Phase 0 — **rancangan, bukan hasil**. Semua threshold adalah placeholder sampai ditetapkan dari validation set. Tidak ada klaim performa atau klaim "pertama di dunia".

## 1. Definisi Masalah

Input: kalimat bersitasi *s* (klaim *c* + konteks), marker sitasi, entri referensi *r*.
Pertanyaan yang **dipisahkan** (Master Prompt §22):
1. **Existence** — apakah publikasi *r* ada?
2. **Metadata validity** — apakah field *r* (DOI, judul, penulis, tahun, venue) sesuai record otoritatif?
3. **Relevance** — apakah publikasi tersebut topikal terhadap *c*?
4. **Evidential support** — apakah isi publikasi (yang dapat diakses) mendukung, tidak mendukung, atau bertentangan dengan *c*?

## 2. Arsitektur

```mermaid
flowchart TD
  A[S1 Document Processing] --> B[S2 Multi-source Metadata Verification]
  B --> C[S3 Semantic Verification]
  B --> D[S4 Hybrid Evidence Retrieval]
  C --> D
  D --> E[S5 NLI]
  B --> G[S7 Decision Engine]
  C --> G
  D --> G
  E --> G
  G --> H[S6 Explanation: template / RAG lokal]
  H --> I[S8 Explainable Output]
```

Catatan urutan: penjelasan (S6) **dibuat setelah** keputusan (S7) dan hanya menjelaskan; ia tidak mengubah status.

## 3. Tahapan

| Stage | Input → Output | Metode (MVP) | Keterbatasan diketahui |
|---|---|---|---|
| S1 Document Processing | PDF/DOCX → sections, sentences, claims, citations, references, mapping | Parser PDF, segmentasi kalimat, heuristik/GROBID | PDF scan (tanpa OCR di MVP), dua kolom, superscript |
| S2 Metadata Verification | *r* → kandidat record + skor per field | DOI lookup; bila tanpa DOI: `query.bibliographic` (Crossref) + OpenAlex/S2 search; skor: title (token-set ratio), author (overlap nama belakang), year (|Δ|), venue (fuzzy/ISSN) | Variasi transliterasi nama; preprint vs versi terbit |
| S3 Semantic Verification | *c* × {abstrak, judul} → cosine | Sentence-Transformers | **Similarity ≠ kebenaran** |
| S4 Hybrid Retrieval | *c* × korpus evidence → top-k chunk | BM25 + FAISS dense, gabung RRF (k=60 default literatur), rerank cross-encoder opsional | Hanya abstrak bila full-text OA tidak ada |
| S5 NLI | (premis=chunk, hipotesis=*c*) → P(E/N/C) | DeBERTa-v3 NLI; agregasi max | Lemah pada angka, negasi, kondisi eksperimen; domain shift dari MNLI/FEVER |
| S6 Explanation | keputusan + evidence → teks | Template deterministik (default); RAG lokal opsional dengan verifikasi pasca-generasi | LLM dapat berhalusinasi → hanya boleh mengutip evidence set |
| S7 Decision Engine | semua sinyal → status final + confidence | Aturan berurutan + threshold dari validation set + abstention | Threshold domain-specific |
| S8 Explainable Output | — | Lihat 09 §4.4 | — |

## 4. Evidence Acquisition Policy

Urutan sumber: (1) dokumen yang diunggah pengguna untuk referensi itu, (2) full-text OA legal (PMC OA, OA location OpenAlex/S2 `openAccessPdf`), (3) abstrak dari provider. Tidak ada paywall bypass. Setiap evidence menyimpan: teks, publikasi sumber, DOI, URL, section, halaman, skor retrieval, waktu pengambilan, lisensi.

## 5. Decision Engine (draft aturan)

Notasi: `τ_*` = threshold dari validation set. `E,N,C` = probabilitas NLI teragregasi.

```
1. if provider_coverage == none (offline / semua provider gagal):            → UNVERIFIED
2. if not exists(r):
       if fabrication_indicators(r) >= 2:                                     → SUSPECTED_FABRICATED
       else:                                                                   → UNVERIFIED
3. if exists(r) and metadata_mismatch_severity(r) >= critical:                → INVALID_METADATA
       (catatan: tetap lanjut ke 4–6 dan simpan status sekunder untuk laporan)
4. if no_evidence_text(r):                                                    → INSUFFICIENT_EVIDENCE
5. if relevance(c, r) < τ_irr and max_retrieval_score < τ_ret:                → IRRELEVANT_CITATION
6. if C >= τ_c and C > E:                                                     → CONTRADICTORY
   elif E >= τ_e:                                                             → SUPPORTED
   elif evidence_scope == abstract_only and E < τ_e:                          → INSUFFICIENT_EVIDENCE
   else:                                                                       → UNSUPPORTED
7. confidence = calibrated(margin) if calibrator fitted else raw (ditandai "uncalibrated")
8. abstain (→ INSUFFICIENT_EVIDENCE/UNVERIFIED) if confidence < τ_abstain
```

Prinsip: **"tidak ditemukan bukti" ≠ "klaim salah"**. UNSUPPORTED hanya dipakai bila evidence yang relevan *tersedia* (full-text atau abstrak yang cukup) namun tidak mendukung — definisi operasional final ditetapkan di annotation guideline (15 §5).

## 6. Indikator Fabrikasi (≥2 independen untuk SUSPECTED_FABRICATED)

| Indikator | Contoh |
|---|---|
| I1 DOI tidak resolve di Crossref/doi.org **dan** tidak ada di OpenAlex/S2 | DOI berformat valid tapi 404 di semua |
| I2 DOI resolve ke karya lain (judul sim < τ) | DOI milik paper berbeda |
| I3 Judul tidak ditemukan di ≥2 provider dengan pencarian fuzzy | |
| I4 Kombinasi penulis–venue–tahun tidak konsisten (penulis nyata, venue tak menerbitkan pada tahun itu) | |
| I5 Venue/jurnal tidak ditemukan di registry sumber (OpenAlex sources / ISSN) | |
| I6 Pola khas generasi (mis. volume/halaman tidak mungkin) | heuristik, bobot rendah |

Satu indikator saja → `UNVERIFIED` + finding. Daftar ini akan disesuaikan dengan taksonomi literatur (HALLMARK 14 tipe, CiteTracer 12 kode) setelah SLR.

## 7. Calibration & Abstention
- Kalibrasi (temperature scaling / isotonic) dipasang pada validation split; laporkan ECE & reliability diagram.
- Kurva risk–coverage untuk mengevaluasi abstensi (selective classification).
- Confidence **tidak ditampilkan sebagai probabilitas** bila belum dikalibrasi.

## 8. Posisi terhadap Literatur 2025–2026 (awal, wajib diperluas lewat SLR)

| Karya | Fokus | Tumpang tindih dengan HCV-RAG |
|---|---|---|
| CiteTracer — Li, Lin, Ma (arXiv 2605.08583) | Multi-agent, field-level adjudication, taksonomi 12 kode (Real/Potential/Hallucinated); benchmark 2.450 sintetis + 957 fabrikasi nyata (ICLR 2026) | Existence + metadata verification multi-sumber |
| HALLMARK — Kim, Brendel, Reizinger (arXiv 2607.18360) | Benchmark 2.526 entri BibTeX, 14 tipe halusinasi; mengevaluasi LLM, DOI lookup, verifier rule-based | Benchmark untuk S2; temuan FPR bervariasi besar antar model |
| SciCiteVal — Liu, Zhou, Labbé (LREC 2026) | Pasangan konteks sitasi ↔ passage bukti full-text; Correct/Incorrect/Unrelated | S4–S5 (support verification) |
| VeriCite (taksonomi/dataset) — Liu, Zhou, Portet, Labbé (arXiv 2611.38957) | 1.453 sitasi, 9 kategori error + Correct; benchmark LLM | S5/S7 taksonomi misrepresentation; **konflik nama** |
| RefVerifier — Mocan, Angermeir, Kreitz (arXiv 2609.07652) | Pipeline semi-otomatis untuk reviewer: claim detection, metadata, OA PDF, evidence localization, verdict + penjelasan | Hampir seluruh pipeline end-to-end |
| AtomGPT Hallucination Detector (arXiv 2607.09774) | LLM + Semantic Scholar tool calling | S2 |
| SciFact (Wadden et al., 2020) | Klaim ilmiah vs abstrak; SUPPORT/REFUTE/NEI | S5; dataset pendukung (CC BY-NC 2.0) |

**Implikasi:** "mengintegrasikan metadata verification + retrieval + NLI" kemungkinan besar **bukan** kebaruan. Kandidat novelty (hipotesis, wajib divalidasi SLR + disetujui pembimbing):
- **N1 – Local small-model pipeline vs LLM-judge:** kualitas vs biaya/latensi/privasi pada perangkat konsumen (CPU), termasuk FPR yang menjadi masalah utama menurut HALLMARK.
- **N2 – Abstention terkalibrasi** dengan dua kelas netral (Unverified vs Insufficient Evidence) dan evaluasi risk–coverage — banyak detektor masih biner.
- **N3 – Kontribusi multi-source** (provider ablation) terhadap coverage dan FPR existence/metadata.
- **N4 – Cross-lingual:** naskah berbahasa Indonesia yang mengutip sumber berbahasa Inggris (klaim ID vs abstrak EN) — perlu dicek apakah sudah ada dataset/studi.

## 9. Mode Explanation
| Mode | Deskripsi | Dipakai di |
|---|---|---|
| `template` | Kalimat deterministik dari sinyal & evidence (reproducible 100%) | Default produk, M7 utama |
| `rag:<model>` | LLM lokal merangkum evidence; DOI/judul yang tidak ada di evidence set dibuang; status tetap dari S7 | Opsional; dievaluasi faithfulness |

## 10. Referensi
- https://arxiv.org/abs/2605.08583 · https://arxiv.org/abs/2607.18360 · https://aclanthology.org/2026.lrec-1.125/ · https://arxiv.org/html/2611.38957 · https://arxiv.org/abs/2609.07652 · https://arxiv.org/pdf/2607.09774 · https://github.com/allenai/scifact
