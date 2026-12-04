# 16 — Research Experiment Plan

> Status: Draft Phase 0 · Tidak ada hasil eksperimen di dokumen ini. Semua angka adalah rencana.

## 1. Pertanyaan Riset → Eksperimen

| RQ | Eksperimen | Dataset | Metrik utama |
|---|---|---|---|
| RQ1 Deteksi otomatis halusinasi sitasi | E1 existence/metadata/fabrication | DS-META (+HALLMARK/CiteTracer bila boleh) | Macro-F1, FPR (valid ditandai salah), detection rate per tipe |
| RQ2 Relevansi semantik klaim–referensi | E2 similarity vs label relevan/irrelevant | DS-SUPPORT | AUROC, F1 @ τ_irr |
| RQ3 Integrasi metadata + hybrid retrieval + RAG + NLI | E3 end-to-end M7 | DS-SUPPORT, DS-EXT | Macro-F1 8 status, P@K/R@K/MRR evidence |
| RQ4 HCV-RAG vs baseline | E4 M1–M7 | DS-SUPPORT test | Macro/weighted F1, uji signifikansi |
| RQ5 Multi-source vs single-source | E5 provider ablation | DS-META | Coverage, DOI match acc, metadata completeness/consistency, F1 |
| RQ6 Keputusan transparan & terlacak | E6 explanation faithfulness + audit trace | Subset 100 item | Faithfulness (manual/otomatis), % keputusan dengan evidence terlacak |

## 2. Baseline (definisi konsisten)

Semua model menerima input yang sama: `(claim, context, reference_entry, evidence_scope)` dan mengeluarkan salah satu dari 8 status + confidence.

| Kode | Definisi operasional |
|---|---|
| M1 Metadata only | Hanya S2; status ∈ {valid → SUPPORTED*, invalid → INVALID_METADATA/SUSPECTED_FABRICATED, not found → UNVERIFIED}. *Catatan: M1 tidak bisa menilai dukungan; dievaluasi pada subtugas existence/metadata dan pada 8 status dengan pemetaan eksplisit (dilaporkan sebagai batas bawah). |
| M2 TF-IDF + cosine | S2 + similarity TF-IDF klaim↔abstrak; threshold dari val |
| M3 Sentence-BERT | S2 + similarity embedding; threshold dari val |
| M4 LLM only | LLM (lokal via Ollama, atau API eksternal *khusus eksperimen* bila disetujui D7) menerima klaim + entri referensi **tanpa** retrieval; prompt tetap & dipublikasikan |
| M5 RAG only | LLM + evidence hasil retrieval, tanpa NLI/decision engine |
| M6 Semantic + NLI | S2 + S3 + S5 (tanpa hybrid retrieval: premis = abstrak utuh) |
| M7 HCV-RAG | Pipeline penuh (14) |

## 3. Ablation
Full M7; −Metadata (S2); −Semantic (S3); −Hybrid retrieval (dense saja / BM25 saja / tanpa retrieval); −NLI (similarity saja); −Generative explanation (template vs RAG; hanya mempengaruhi kualitas penjelasan). Bandingkan: F1, P@K/MRR, waktu proses, memori, kualitas penjelasan, coverage.

## 4. Provider Evaluation (Master Prompt §33)
Konfigurasi: Crossref only, OpenAlex only, PubMed only, S2 only, Scopus only (bila entitlement), dan kombinasi yang tercantum + All available. Google Scholar **dikeluarkan** dari evaluasi otomatis (manual import only). Analisis per disiplin (PubMed = biomedis).

## 5. Protokol
- Threshold & kalibrasi hanya dari **validation split**; test split disentuh sekali per konfigurasi final.
- Seed tetap {13, 42, 2026} untuk komponen stokastik (LLM sampling temperature=0 bila memungkinkan); laporkan mean ± sd.
- Cache provider dibekukan (snapshot) untuk run evaluasi agar reproducible; tanggal snapshot dicatat.
- Hardware & versi library dicatat otomatis (`experiment_runs.hardware_json`).
- Uji signifikansi: McNemar untuk pasangan klasifier; bootstrap CI 95% untuk F1; koreksi multiple comparison (Holm).
- Metrik abstensi: coverage, selective risk, AURC; kalibrasi: ECE, Brier.
- Biaya: waktu per item, CPU/RAM/GPU, biaya API (USD) untuk M4/M5 eksternal dan kredit OpenAlex.

## 6. Error Analysis
Kategorisasi kesalahan: angka/satuan, negasi, hedging, klaim majemuk, evidence tidak tersedia (abstract-only), metadata preprint vs published, nama penulis non-Latin, cross-lingual.

## 7. Threats to Validity
Bias domain (CS/biomed), label sintetis tidak representatif, drift API provider, model NLI umum vs domain sains, ukuran sampel anotasi.

## 8. Artefak yang Dipublikasikan
Kode (repo), konfigurasi run, dataset (bagian berlisensi terbuka), guideline, laporan agreement, tabel hasil dengan CI.
