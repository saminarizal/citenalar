# 24 — Panduan Experiment Lab

> Implementasi: `ai-engine/app/lab` (Phase 4c). Protokol: docs/16 §5. Skema dataset: docs/15 §3.

## 1. Format dataset (JSONL, satu item per baris)

Wajib: `citation_id`, `claim_text`, `ground_truth` (salah satu dari 8 status), `split` (`train|val|test`), `source_group`.
Dipakai bila ada: `citation_context`, `reference_raw`, `reference_title`, `authors[]`, `publication_year`, `doi`, `venue`,
`abstract`, `evidence_text`, `evidence_source_type` (`abstract|fulltext|user_document`), `error_origin` (`natural|synthetic`),
`dataset_version`, `license`. Kolom lain dari docs/15 dipertahankan apa adanya.

## 2. Alur standar

```bash
cd ai-engine
uv sync --extra ml                                   # paket ML
python -m app.lab validate DS.jsonl                  # duplikat, label, kebocoran source_group antar split
python -m app.lab snapshot DS.jsonl --out snap.jsonl # bekukan hasil provider (bertanggal) — sekali per dataset
python -m app.lab run --dataset DS.jsonl --snapshot snap.jsonl --method M7 --split val
python -m app.lab tune runs/<run-val> --out tuned-M7.json          # hanya split val
python -m app.lab run --dataset DS.jsonl --snapshot snap.jsonl --method M7 --split test --thresholds tuned-M7.json
python -m app.lab compare runs/<M1-test> runs/<M7-test> ...         # McNemar + Holm, bootstrap CI selisih macro-F1
```

- `--metadata-source provided` = mode *support-only*: metadata dari dataset (label `match_method=provided`), hanya
  mengevaluasi S3–S7. Dipakai untuk benchmark eksternal tanpa DOI (mis. SciFact).
- `--retrieval bm25|dense|hybrid` = ablasi retrieval M7.
- Model diambil dari `--models-dir` (struktur `models/<id>/` + `manifest.json`); commit model dicatat di `config.json`.
- Kredensial provider untuk `snapshot` dibaca dari environment (lihat `app/cli.py`), tidak dari file.

### Kalibrasi skor NLI (M6/M7)

```bash
python -m app.lab calibrate runs/<run-val-M7> --out calibrators-M7.json          # Platt + isotonik, hanya split val
python -m app.lab calibration-eval runs/<run-test-M7> --calibrators calibrators-M7.json
```

- `metrics.json["calibration"]` (otomatis untuk M6/M7): kalibrasi skor mentah sebagai peluang biner, yaitu
  `entail_supported` (skor entail → gold *supported*) dan `contradict_contradictory`, berisi ECE, MCE, Brier, dan
  10 bin reliabilitas; serta `selective` (kurva risiko–cakupan menurut confidence keputusan, AURC, risiko pada
  cakupan 25/50/75/100%).
- `calibration-eval` membandingkan skor mentah dengan skor hasil kalibrator di split lain. Kalibrator tidak boleh
  di-fit di split test.
- Kalibrator belum dipakai oleh aplikasi; skor di aplikasi tetap ditandai "belum dikalibrasi" sampai kalibrator
  dari DS-SUPPORT (bukan SciFact) tersedia dan disetujui.

## 3. Isi setiap run (`runs/<waktu>-<metode>/`)

| File | Isi |
|---|---|
| `config.json` | metode, konfigurasi pipeline + ambang, sha256 dataset & snapshot + tanggal snapshot, seed, model `repo@commit`, versi library, perangkat keras, commit git, durasi |
| `predictions.jsonl` | per item: gold, prediksi, keputusan + aturan, metadata, sinyal dukungan, id evidence, waktu |
| `metrics.json` | akurasi, macro/weighted F1, bootstrap CI 95% macro-F1, per kelas, confusion matrix, tingkat abstain, akurasi selektif — total dan per `error_origin` |

## 4. Aturan pelaporan
- Angka hanya dari run dengan `config.json` lengkap; sertakan `run_id`.
- Split test dijalankan dengan ambang beku dari `tune`; runner memberi peringatan bila ambang masih provisional.
- Item sintetis dilaporkan terpisah (`metrics.json` memisahkan `natural`/`synthetic`).
- M1 memakai pemetaan eksplisit "referensi valid → supported*" (batas bawah; docs/16 §2).

## 5. SciFact (DS-EXT)
`python -m app.lab import-scifact <folder data SciFact> --out scifact.jsonl`. Pemetaan: SUPPORT→supported,
CONTRADICT→contradictory, dokumen dikutip tanpa evidence→insufficient_evidence; `claims_train`→val, `claims_dev`→test.
Workflow `lab-scifact` (manual, GitHub Actions) menjalankan M2/M3/M6/M7 dengan protokol di atas. Ini **adaptasi** untuk
pembanding eksternal, bukan dataset DS-SUPPORT tesis.

## 6. DS-META (RQ1, RQ5)
Referensi nyata dari Crossref + perturbasi sintetis terkontrol (`app/lab/ds_meta.py`).

```bash
python -m app.lab fetch-crossref-sample --n 250 --out seeds.jsonl   # sampel acak; BEKUKAN berkasnya (tak bisa di-seed)
python -m app.lab build-meta seeds.jsonl --out ds-meta.jsonl --seed 13 --check-doi
```

- Per karya seed: 1 item `valid` (natural) + 1 perturbasi (bergilir: `incorrect_title`, `incorrect_author`, `incorrect_year`,
  `incorrect_venue`, `invalid_doi`) + 1 `fabricated` tiap 5 karya. Semua perturbasi/fabrikasi diberi `error_origin=synthetic`.
- Rincian perturbasi (`perturbation.original/new`) dan `meta_label` disimpan per item. `--check-doi` memastikan DOI rekaan tidak terdaftar di Crossref.
- Split val/test 50/50 per karya seed (grouped). Fabrikasi mengikuti split karya asal potongan judulnya.
- `ground_truth` (8 status): valid→supported (pemetaan M1), kesalahan metadata apa pun→invalid_metadata, fabricated→suspected_fabricated.
- `run` otomatis menambah `metrics.json["meta"]` untuk dataset ini: coverage, FPR pada referensi valid, deteksi field per jenis (strict = `mismatch`, lenient = `mismatch|minor`), deteksi fabrikasi.
- `tune` untuk M1 memilih kebijakan `invalid_metadata_min_severity` × `fabrication_min_indicators` ∈ {2, 3} (CN-045) di val.
- Workflow `lab-meta` (manual) menjalankan snapshot per konfigurasi provider (evaluasi provider, docs/16 §4), lalu M1 val → tune → test (default & hasil tuning), serta perbandingan antar konfigurasi. Hanya keluaran Crossref/OpenAlex (CC0) yang diunggah utuh; konfigurasi lain hanya metrik.

## 7. Anotasi DS-SUPPORT
Lihat [docs/25-annotation-guideline.md](25-annotation-guideline.md): `candidates` → `annotate-export` (buta, per anotator) → `agreement` (κ Cohen + CI, α Krippendorff, matriks kebingungan) → `adjudicate` (label akhir + `agreement_flag`, grouped split per dokumen).
