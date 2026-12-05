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
