# 08 — API Contract (Desktop ↔ AI Engine)

> Status: Draft Phase 0 · Format final: OpenAPI 3.1 di `ai-engine/openapi.yaml` (Phase 1). Semua endpoint di bawah `/v1`, hanya di `127.0.0.1`.

## 1. Konvensi

- Header wajib: `Authorization: Bearer <session_token>`; `X-Request-Id` (UUID).
- JSON UTF-8; waktu ISO-8601 UTC; ID = UUIDv7 string.
- Error envelope:
```json
{ "error": { "code": "PROVIDER_RATE_LIMITED", "message": "…", "provider": "openalex",
             "retry_after_s": 30, "request_id": "…" } }
```
- Kode error: `UNAUTHORIZED`, `VALIDATION_ERROR`, `NOT_FOUND`, `PROVIDER_AUTH_REQUIRED`, `PROVIDER_SUBSCRIPTION_REQUIRED`, `PROVIDER_RATE_LIMITED`, `PROVIDER_UNAVAILABLE`, `QUERY_UNSUPPORTED`, `MODEL_NOT_INSTALLED`, `JOB_CANCELLED`, `INTERNAL`.
- Job asinkron: `202 Accepted` + `{ "job_id": "…" }`; event SSE di `/v1/jobs/{id}/events`.

## 2. Handshake Startup

Engine dijalankan oleh Desktop: `citenalar-engine --data-dir <path> --parent-pid <pid>`
Baris pertama stdout (satu kali):
```json
{"citenalar_engine":"ready","port":53127,"token":"<base64url 32 bytes>","version":"0.1.0","api":"v1"}
```

## 3. Endpoint

### System
| Method | Path | Deskripsi |
|---|---|---|
| GET | `/v1/health` | `{status, version, uptime_s, models_loaded[], device}` |
| GET | `/v1/system/hardware` | CPU, RAM, GPU (CUDA/MPS), disk bebas |
| GET | `/v1/system/process` | Sumber daya proses engine saja: RSS (MB), CPU % (satu inti = 100; `null` pada panggilan pertama), thread, uptime |
| POST | `/v1/system/shutdown` | Shutdown terkendali |

### Providers
| Method | Path | Deskripsi |
|---|---|---|
| GET | `/v1/providers` | Daftar provider + capability + status |
| PUT | `/v1/providers/{id}/credentials` | `{api_key?, insttoken?, email?}` — disimpan di memori saja |
| PUT | `/v1/providers/{id}/settings` | timeout, rps, max_results, enabled |
| POST | `/v1/providers/{id}/test` | Test Connection → `{status, latency_ms, detail, quota?}` |

### Search
| Method | Path | Deskripsi |
|---|---|---|
| POST | `/v1/search/translate` | Preview translated query per provider (tanpa eksekusi) |
| POST | `/v1/search` | Mulai job pencarian (202) |
| GET | `/v1/search/{job_id}/results` | Hasil ter-normalisasi + dedup (paging) |
| GET | `/v1/search/{job_id}` | Status job + status per provider (polling) |
| DELETE | `/v1/jobs/{job_id}` | Cancel (hasil parsial tetap tersedia) |
| GET | `/v1/cache/stats` · DELETE `/v1/cache[?provider=]` | Statistik / kosongkan cache engine.db |

Request `POST /v1/search`:
```json
{
  "query": {
    "keywords": "citation hallucination detection",
    "title": null, "author": null, "doi": null, "pmid": null,
    "exact_phrase": null, "exclude": ["survey"],
    "year_from": 2020, "year_to": 2026,
    "journal": null, "issn": null, "document_type": null,
    "open_access": null, "min_citations": null,
    "boolean": null
  },
  "providers": ["crossref", "openalex", "s2", "pubmed"],
  "max_results_per_provider": 100,
  "sort": "relevance",
  "dedup": true
}
```
Item hasil:
```json
{
  "cluster_id": "…",
  "title": "…", "authors": ["…"], "year": 2025, "venue": "…", "publisher": "…",
  "identifiers": {"doi": "10.…", "openalex": "W…", "s2": "…", "pmid": null, "scopus_eid": null},
  "citation_counts": [{"provider": "openalex", "count": 134, "retrieved_at": "…"},
                      {"provider": "crossref", "count": 120, "retrieved_at": "…"}],
  "abstract_available": true, "open_access": true, "fulltext_available": "oa_pdf",
  "sources": ["openalex", "crossref"],
  "field_provenance": {"title": "crossref", "year": "openalex"},
  "relevance_score": 0.82,
  "metadata_status": "consistent|conflict"
}
```
**Implementasi Phase 3 (2026-12-05):** progres dibaca dengan *polling* `GET /v1/search/{job_id}` (Desktop: tiap 750 ms); SSE ditunda karena polling cukup untuk durasi job pencarian dan lebih sederhana di BlazorWebView. Status per provider: `pending|running|completed|failed|timed_out|skipped|cancelled`, dengan `count`, `total` (menurut sumber), `cached`/`cached_at`, `warnings`, `translated_query` (sintaks asli + filter pasca-ambil), `error`. `query` menerima juga `pmid`, `exact_phrase`, `exclude[]`, `journal`, `issn`; `keywords` menerima sintaks boolean (`AND/OR/NOT` huruf besar, `"frasa"`, `-kata`, `title:`, `author:`, kurung). `authors` di item hasil berupa objek `{name, given, family, orcid}`; `metadata_status` = `single_source|consistent|conflict`, ditambah `conflicts[]`, `possible_duplicates[]`, `members[]` (provider, peringkat, `retrieved_at`). `relevance_score` = Reciprocal Rank Fusion (k=60) atas peringkat provider, dinormalisasi 0–1 — ukuran kesepakatan peringkat, bukan kebenaran. Urutan hasil: `relevance|year_desc|year_asc|title|citations:<provider>` (tidak ada urutan sitasi lintas provider).

#### Pemberitahuan editorial (retraksi)

Setiap rekaman (`UnifiedRecord`) di hasil pencarian, verifikasi (`metadata.matched`), dan rekomendasi membawa:

- `notices[]`: `{type, label, notice_doi, date, source, provider}`. `type` ∈ `retraction`, `withdrawal`,
  `expression_of_concern`, `correction`, `other`. Sumber: field `updated-by` Crossref, yang memuat data penerbit
  (`source="publisher"`) dan Retraction Watch (`source="retraction-watch"`).
- `notices_checked`: `true` bila status sudah dicek di Crossref (rekaman ikut dari Crossref, atau DOI-nya dicek
  terpisah dengan `filter=doi:a,doi:b`, 20 DOI per permintaan). `false` = tidak diketahui (tanpa DOI, DOI tidak
  ada di Crossref, atau Crossref gagal dihubungi), bukan "tidak ditarik".

Retraksi tidak mengubah status verifikasi (status menilai klaim dan metadata). Ia muncul sebagai temuan
`notice_retraction` (severity `error`) di `decision.findings` dan di penjelasan; `expression_of_concern` → `warning`,
`correction` → `info`. Di rekomendasi, karya yang ditarik selalu diurutkan paling bawah.

### Import / Documents
| Method | Path | Deskripsi |
|---|---|---|
| POST | `/v1/import/bibliographic` | `{path, format: bibtex|ris|csv|json|…}` → records ter-normalisasi |
| POST | `/v1/documents/parse` | `{path}` (relatif/di dalam data dir engine; selain itu 400) **atau** `{filename, content_base64}`; `include_sentences?` → sinkron: `document` (bagian, peringatan, parser) + `extraction` (gaya sitasi, citations + status pemetaan `mapped/ambiguous/unmatched`, references terparse, claims dengan konteks, statistik). Implementasi Phase 4a. |
| POST | `/v1/verify/reference` | `{reference: {raw?, doi?, title?, authors[], year?, venue?}, providers?, lang?}` → `metadata` (existence `found/not_found/unknown`, coverage, field checks, severity, indikator I1–I3/I6, attempt per provider) + `decision` (aturan 14 §5, `rules_fired`, `calibrated=false`) + `explanation` (template). Implementasi Phase 4a. |

#### Naskah berkomentar

`POST /v1/documents/annotate` `{path, annotations[{claim?, marker?, text}], author?}` → `{filename, content_base64,
report{placed, not_found, placements[{index, anchor, paragraph}]}}`. `path` harus berada di folder data engine dan
berformat `.docx`; file asli tidak ditulis ulang. Setiap anotasi ditempel sebagai komentar Word pada `marker` di
dalam kalimat `claim` (`anchor="marker"`), atau pada seluruh kalimat (`"sentence"`) bila penanda tidak ditemukan;
`claim` kosong = komentar ringkasan di paragraf pertama (`"document"`). Klaim yang tidak ditemukan dilaporkan
(`anchor=null`) dan tidak ditempel di tempat lain. Isi komentar disusun aplikasi dari template.

### LLM lokal dan parafrase berjejak (eksperimen)

Ollama dipasang pengguna dan dipanggil hanya di alamat loopback (`CITENALAR_OLLAMA_URL`, default
`http://127.0.0.1:11434`; alamat lain ditolak). `GET /v1/llm/status` → `{available, url, version, models[],
default_model, message}`. `POST /v1/paraphrase {sources[{source_id, citation, sentences[]}], topic?, lang, model,
max_sentences}` → `{paragraph, sentences[{text, cited_text, claimed[], status, entail, contradict, copy_overlap,
best_match, evidence[], notes[]}], accepted, rejected, llm{total_ms, load_ms, prompt_tokens, prompt_ms,
output_tokens, output_ms}, tokens_per_s, checks, thresholds, timings_ms, notes}`. `status` ∈ `supported`,
`synthesis` (beberapa sumber disebut; gabungannya entail tetapi tidak ada satu kalimat sumber yang entail sendirian;
`single_entail` = dukungan satu sumber terbaik), `too_close` (≥ 60% 4-gram sama dengan sumber), `not_supported` (entail < 0,5), `unknown_source`, `no_source`.
Sejak 0.1.7: LLM selalu menulis dalam bahasa Inggris dan klaim (`topic`) hanya konteks. Kalimat berstatus
`not_supported`, `no_source`, `unknown_source`, atau `too_close` dikirim sekali ke putaran perbaikan (satu kalimat
per kalimat sumber) dan diperiksa lagi dengan ambang yang sama; hasilnya `repaired: true` per kalimat, serta
`rejected_first_round` dan `repaired` (jumlah yang lolos) di hasil. Untuk `lang: "id"`, kalimat `supported` dan
`synthesis` diterjemahkan setelah diperiksa (`translation`, `cited_translation`; tidak diperiksa ulang),
`checked_lang = "en"`, `translated`, dan `paragraph` memakai terjemahan. Terjemahan gagal → `lang = "en"` dan
paragraf bahasa Inggris. `timings_ms` menambah `repair` dan `translate`.
`POST /v1/llm/benchmark {model, lang}` menjalankan contoh sintetis tetap. Galat: Ollama mati → 503
`PROVIDER_UNAVAILABLE`; model belum diunduh → 404 `MODEL_NOT_INSTALLED`; model pemeriksa belum terpasang → 409.

### Zotero

`POST /v1/zotero/key|collections|import|export`, semua dengan `api_key` di body (bukan URL); engine tidak menyimpan
atau mencatat key. `key` → `{user_id, username, can_read, can_write}`. `collections` → `{user_id, collections[{key,
name, parent, num_items}]}`. `import {collection_key?}` → `{items[Publication provider="zotero"], library_version,
skipped}` (item tingkat atas, tanpa lampiran/catatan). `export {collection_key?, items[{title, authors, year, venue,
doi, abstract, url, document_type}]}` → `{created, existing, failed, outcomes[{index, outcome, key, message}]}`;
item yang DOI (atau judul, bila tanpa DOI) sudah ada di Zotero berstatus `exists` dan tidak dibuat lagi. Galat
Zotero: 403 → `PROVIDER_AUTH_REQUIRED`, 404 → `NOT_FOUND`, 429 → `PROVIDER_RATE_LIMITED`, lainnya 502.

### Verification (HCV-RAG)
| Method | Path | Deskripsi |
|---|---|---|
| POST | `/v1/verify` | Job verifikasi dokumen/daftar referensi |
| POST | `/v1/verify/citation` | Verifikasi tunggal sinkron (klaim + referensi) untuk UI interaktif. **Phase 4b:** body `{claim, context?, reference, evidence_texts?[{text, label?, source_type}], config{method M1/M2/M3/M6/M7, providers?, top_k, retrieval, thresholds, similarity_threshold?, lang}}` → `metadata`, `evidence[]` (skor bm25/dense/rrf + asal), `support`, `nli` (per potongan + agregat), `decision`, `explanation`, `models` (`repo@commit`), `timings_ms`. Model belum terpasang → 409 `MODEL_NOT_INSTALLED`. |
| GET | `/v1/verify/{job_id}` | Status job: `phase` (metadata → support → finished), `done/total`, referensi unik terverifikasi, hitungan per status, error per item, model `repo@commit` |
| GET | `/v1/verify/{job_id}/results` | Hasil per sitasi (paging `offset/limit`; urutan sesuai permintaan) |
| GET | `/v1/verify/{job_id}/report` | `format=html|csv|json`, `lang=id|en`; HTML mandiri siap cetak ke PDF; CSV aman dari formula injection |
| DELETE | `/v1/models/{id}` | Hapus model terpasang |

**Implementasi Phase 5a:** `POST /v1/verify` menerima `{claims:[{citation_id, claim, context?, marker?, reference_id, reference{raw?,doi?,title?,authors[],year?,venue?}, evidence_texts?}], config (PipelineConfig), reference_concurrency, document_name}` — daftar klaim final dari Desktop setelah pengguna meninjau pemetaan. Metadata diverifikasi sekali per `reference_id`. Model yang dibutuhkan metode diperiksa sebelum job dimulai (409 `MODEL_NOT_INSTALLED`). Cancel lewat `DELETE /v1/jobs/{job_id}` (hasil yang sudah selesai dipertahankan). Isi dokumen tidak dikirim ke provider; hanya DOI/judul/penulis referensi.

**Pemakaian Desktop (Phase 5b):** halaman Verifikasi mengirim `{path: "documents/<sha256>.<ext>"}` ke `/v1/documents/parse`, menampilkan pemetaan untuk ditinjau (referensi ambigu/tidak cocok tidak ikut sampai dipilih pengguna; DOI/judul dapat dikoreksi), lalu mengirim `POST /v1/verify`. Status di-poll tiap ±0,8 dtk; setelah selesai semua hasil diambil (paging 500) dan disimpan ke `verification_results.result_json`. Laporan diambil dari `/report` dan disimpan di `<data>/exports/`.

Rancangan awal (Phase 0) — dipertahankan sebagai acuan; bentuk aktual mengikuti paragraf Implementasi Phase 5a di atas:

Request `POST /v1/verify`:
```json
{
  "document_id": "…",
  "claims": [{"claim_id": "…", "text": "…", "context": "…",
              "reference": {"raw": "…", "doi": "10.…", "title": "…", "authors": ["…"], "year": 2021, "venue": "…"}}],
  "config": {
    "providers": ["crossref", "openalex", "s2"],
    "evidence_scope": ["abstract", "oa_fulltext", "user_documents"],
    "models": {"embedding": "…@rev", "nli": "…@rev", "reranker": null, "generator": null},
    "thresholds_profile": "default-v0",
    "explanation_mode": "template",
    "seed": 42
  },
  "consent": {"send_fulltext_external": false}
}
```
Hasil per sitasi (selaras `verification_results`):
```json
{
  "claim_id": "…",
  "existence": {"status": "found", "matched": {"doi": "…", "source": "crossref", "match_score": 0.97}},
  "metadata": {"status": "mismatch", "fields": {"year": {"cited": 2019, "found": 2021}, "title": {"sim": 0.98}}},
  "relevance": {"score": 0.71, "model": "…@rev", "note": "similarity is not evidence of truth"},
  "evidence": [{"text": "…", "source_type": "abstract", "doi": "…", "url": "…", "section": "abstract",
                "page": null, "bm25": 7.1, "dense": 0.68, "rrf": 0.031, "retrieved_at": "…"}],
  "nli": {"label": "entailment", "probs": {"entailment": 0.81, "neutral": 0.15, "contradiction": 0.04}, "model": "…@rev"},
  "final_status": "supported",
  "confidence": 0.78, "calibrated": false,
  "findings": [{"type": "incorrect_year", "severity": "warning"}],
  "explanation": {"mode": "template", "text": "…"},
  "verified_at": "…"
}
```

### Rekomendasi sitasi

| Method | Path | Fungsi |
|---|---|---|
| POST | `/v1/recommend` | Cari publikasi yang abstraknya mendukung sebuah klaim |

Request: `claim` (10–2000 karakter, penanda sitasi `[n]` dan `(Penulis, 2019)` dibuang), `query` opsional (kosong → kata kunci dari klaim, tanpa kata umum EN/ID, maks. 8), `providers` (default `openalex, s2, crossref`), `year_from`/`year_to`, `per_provider` (≤ 50), `max_candidates` (≤ 50), `require_abstract` (default `true`), `top_k` (kalimat bukti per kandidat).

Proses: pencarian paralel → deduplikasi (urutan RRF) → untuk tiap kandidat berabstrak: relevansi embedding, retrieval hibrida atas kalimat abstrak, NLI, lalu aturan dukungan R4–R8 (`decide_support`, tanpa tahap metadata karena kandidat berasal dari hasil sumber).

Response: `query`, `query_generated`, `providers_searched`, `total_found`, `assessed`, `without_abstract`, `model_status` (`ready`/`not_installed`), `candidates[]` (`record` = UnifiedRecord, `search_rank`, `status` = salah satu status verifikasi atau `not_assessed`, `entail`, `contradict`, `relevance`, `lexical_similarity`, `evidence[]` dengan skor NLI per kalimat, `rules_fired`), `errors[]` per sumber, `notes[]`, `thresholds` (provisional).

Bertahap: `POST /v1/recommend/jobs` (202) → `GET /v1/recommend/jobs/{id}` berisi `state` (running/completed/failed/cancelled), `stage` (searching/loading_models/assessing/done), `assessed`/`to_assess`, dan `result` parsial yang diperbarui tiap 5 kandidat; `DELETE` membatalkan. Maks. 20 job di memori. `POST /v1/models/warmup` memuat model embedding + NLI di thread terpisah (409 `MODEL_NOT_INSTALLED` bila belum terpasang).

Urutan: `supported` → `contradictory` (tetap ditampilkan) → `insufficient_evidence` → `unsupported` → `irrelevant_citation` → `not_assessed`. Tanpa model NLI tidak ada kandidat yang diberi `supported`. Tidak ada yang ditulis ke naskah.

### Bibliometrics
| Method | Path | Deskripsi |
|---|---|---|
| POST | `/v1/bibliometrics` | `{job_id` **atau** `records[], citation_source_provider, reference_year?}` → h, g, i10, cites/paper, cites/year, distribusi tahun/venue/sumber, most cited + `scope_note` (satu provider sitasi saja; cakupan dilaporkan) |

### Models
| Method | Path | Deskripsi |
|---|---|---|
| GET | `/v1/models` | `ml_available` + registry (repo, lisensi, revision dipin, ukuran) + status terpasang/mengunduh/error |
| POST | `/v1/models/{id}/download` | 202; unduh di latar belakang dari Hugging Face pada revision yang dipin; manifest mencatat commit + sha256 per file |
| POST | `/v1/models/{id}/verify` | Bandingkan sha256 file terpasang dengan manifest |
| DELETE | `/v1/models/{id}` | Hapus folder model terpasang (`{model_id, removed}`) |

Desain awal `POST /v1/models/{id}/install` dengan progress SSE diganti `download` + polling `GET /v1/models` (Phase 4–5), konsisten dengan job pencarian dan verifikasi.

### Lab (Research)
| Method | Path | Deskripsi |
|---|---|---|
| GET/POST | `/v1/lab/datasets` | Registry dataset (versi, split, lisensi) |
| POST | `/v1/lab/experiments` | `{model_code: M1..M7|ablation:*, dataset, split, config, seed}` |
| GET | `/v1/lab/experiments/{id}` | Metrik, confusion matrix, artefak |

## 4. Versi & Kompatibilitas
- Semantic versioning API (`/v1`); perubahan breaking → `/v2`.
- Desktop memeriksa `version` engine saat handshake; mismatch major → pesan "perbarui runtime AI".
- Contract test (schemathesis / NSwag-generated client tests) wajib di CI.
