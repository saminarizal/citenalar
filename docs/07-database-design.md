# 07 — Database Design

> Status: Draft Phase 0 · Keputusan: ADR-0003 (dua file SQLite, satu pemilik tulis per file)

## 1. Pembagian Tabel

| `app.db` (.NET / EF Core, pemilik tulis: Desktop) | `engine.db` (Python, pemilik tulis: AI Engine) |
|---|---|
| research_projects, documents, document_sections, scientific_claims, citations, references, publication_metadata*, publication_identifiers*, publication_sources*, authors*, publication_authors*, academic_providers, provider_settings, search_queries, search_history, verification_jobs, verification_results, hallucination_findings, verification_reports, bibliometric_results, model_registry, model_versions, application_settings, audit_logs | metadata_cache, provider_health, search_results (mentah per provider), evidence_sources, evidence_chunks, semantic_scores, nli_predictions, experiment_runs, experiment_results |

\* Tabel publikasi di `app.db` menyimpan **publikasi yang sudah di-import ke workspace** (hasil normalisasi + provenance). Respons mentah per provider tetap di `engine.db` (`search_results.raw_json`) untuk audit/reproducibility.

Catatan: `semantic_scores` dan `nli_predictions` adalah artefak antara di engine; ringkasan final (skor, label, versi model) disalin ke `verification_results` milik .NET.

## 2. ERD (app.db)

```mermaid
erDiagram
  research_projects ||--o{ documents : has
  research_projects ||--o{ search_history : has
  research_projects ||--o{ verification_jobs : has
  documents ||--o{ document_sections : has
  documents ||--o{ scientific_claims : contains
  documents ||--o{ references : lists
  scientific_claims ||--o{ citations : cites
  citations }o--|| references : maps_to
  references }o--o| publication_metadata : resolved_to
  publication_metadata ||--o{ publication_identifiers : has
  publication_metadata ||--o{ publication_sources : provenance
  publication_metadata ||--o{ publication_authors : has
  authors ||--o{ publication_authors : writes
  verification_jobs ||--o{ verification_results : produces
  verification_results }o--|| citations : about
  verification_results ||--o{ hallucination_findings : flags
  verification_jobs ||--o{ verification_reports : exports
  search_history }o--|| search_queries : runs
  academic_providers ||--o| provider_settings : configured_by
  model_registry ||--o{ model_versions : versions
```

## 3. DDL — app.db (SQLite)

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE research_projects (
  id TEXT PRIMARY KEY,                 -- UUIDv7
  title TEXT NOT NULL,
  description TEXT,
  keywords_json TEXT,                  -- ["...", "..."]
  research_questions_json TEXT,
  notes TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE documents (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES research_projects(id) ON DELETE CASCADE,
  file_name TEXT NOT NULL,
  stored_path TEXT NOT NULL,           -- relatif terhadap data dir; divalidasi (anti path traversal)
  mime_type TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  language TEXT,
  parse_status TEXT NOT NULL DEFAULT 'pending',
  parser_version TEXT,
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_documents_project_sha ON documents(project_id, sha256);

CREATE TABLE document_sections (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL,
  heading TEXT, section_type TEXT,     -- intro, method, results, references, ...
  page_start INTEGER, page_end INTEGER,
  text TEXT NOT NULL
);
CREATE INDEX ix_sections_doc ON document_sections(document_id, ordinal);

CREATE TABLE scientific_claims (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  section_id TEXT REFERENCES document_sections(id) ON DELETE SET NULL,
  sentence_text TEXT NOT NULL,
  claim_text TEXT NOT NULL,            -- klaim setelah normalisasi (marker sitasi dihapus)
  context_before TEXT, context_after TEXT,
  page INTEGER, char_start INTEGER, char_end INTEGER,
  extraction_method TEXT NOT NULL      -- 'citation_sentence' | 'model:<name@rev>'
);

CREATE TABLE "references" (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  ordinal INTEGER,
  raw_text TEXT NOT NULL,
  parsed_json TEXT,                    -- title, authors, year, venue, doi hasil parsing
  doi TEXT,
  publication_id TEXT REFERENCES publication_metadata(id) ON DELETE SET NULL,
  is_duplicate_of TEXT REFERENCES "references"(id)
);
CREATE INDEX ix_refs_doc ON "references"(document_id);
CREATE INDEX ix_refs_doi ON "references"(doi);

CREATE TABLE citations (
  id TEXT PRIMARY KEY,
  claim_id TEXT NOT NULL REFERENCES scientific_claims(id) ON DELETE CASCADE,
  marker_text TEXT NOT NULL,           -- "[12]", "(Smith, 2020)"
  reference_id TEXT REFERENCES "references"(id) ON DELETE SET NULL,
  mapping_status TEXT NOT NULL         -- mapped | unmapped | ambiguous
);

CREATE TABLE publication_metadata (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  normalized_title TEXT NOT NULL,
  publication_year INTEGER,
  venue TEXT, publisher TEXT, issn TEXT,
  document_type TEXT,
  abstract TEXT, abstract_source TEXT,
  is_open_access INTEGER, oa_url TEXT,
  field_provenance_json TEXT NOT NULL, -- {"title":"crossref@2026-12-05T..", "year":"openalex@..."}
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX ix_pub_normtitle ON publication_metadata(normalized_title);

CREATE TABLE publication_identifiers (
  publication_id TEXT NOT NULL REFERENCES publication_metadata(id) ON DELETE CASCADE,
  id_type TEXT NOT NULL CHECK (id_type IN ('doi','pmid','pmcid','scopus_eid','openalex','s2','arxiv','isbn')),
  id_value TEXT NOT NULL,
  PRIMARY KEY (id_type, id_value)
);
CREATE INDEX ix_pubid_pub ON publication_identifiers(publication_id);

CREATE TABLE publication_sources (      -- satu baris per provider per pengambilan
  id TEXT PRIMARY KEY,
  publication_id TEXT NOT NULL REFERENCES publication_metadata(id) ON DELETE CASCADE,
  provider_id TEXT NOT NULL REFERENCES academic_providers(id),
  provider_record_id TEXT,
  citation_count INTEGER,              -- TIDAK pernah dijumlahkan lintas provider
  retrieved_at TEXT NOT NULL,
  engine_cache_key TEXT                -- pointer ke engine.db metadata_cache
);

CREATE TABLE authors (
  id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  normalized_name TEXT NOT NULL,
  orcid TEXT, openalex_id TEXT, s2_id TEXT, scopus_author_id TEXT
);
CREATE TABLE publication_authors (
  publication_id TEXT NOT NULL REFERENCES publication_metadata(id) ON DELETE CASCADE,
  author_id TEXT NOT NULL REFERENCES authors(id),
  position INTEGER NOT NULL,
  PRIMARY KEY (publication_id, position)
);

CREATE TABLE academic_providers (
  id TEXT PRIMARY KEY,                 -- 'crossref','openalex','pubmed','s2','scopus','gscholar','gscholar_profile','import'
  display_name TEXT NOT NULL,
  reference_category TEXT NOT NULL,    -- A/B/C/D (kategori PoP-style)
  access_mode TEXT NOT NULL,           -- api | manual_import | extension
  capabilities_json TEXT NOT NULL
);

CREATE TABLE provider_settings (
  provider_id TEXT PRIMARY KEY REFERENCES academic_providers(id),
  enabled INTEGER NOT NULL DEFAULT 1,
  endpoint TEXT,
  secret_ref TEXT,                     -- NAMA kunci di secure storage, BUKAN nilai key
  insttoken_ref TEXT,
  contact_email TEXT,                  -- untuk Crossref mailto / NCBI email
  timeout_ms INTEGER NOT NULL DEFAULT 15000,
  max_results INTEGER NOT NULL DEFAULT 100,
  rate_limit_rps REAL,
  cache_ttl_hours INTEGER NOT NULL DEFAULT 168,
  last_status TEXT, last_success_at TEXT, last_error TEXT
);

-- Diimplementasikan Phase 3 sebagai migrasi v2 (desktop/CiteNalar.Infrastructure/Persistence/AppDatabase.cs,
-- tabel schema_version). Permintaan identik (query_json sama) memakai satu baris search_queries.
CREATE TABLE search_queries (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  query_json TEXT NOT NULL,            -- SearchRequestDto lengkap (query + sumber + opsi) untuk re-run identik
  providers_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_run_at TEXT,
  run_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE search_history (
  id TEXT PRIMARY KEY,
  project_id TEXT REFERENCES research_projects(id) ON DELETE SET NULL,
  query_id TEXT NOT NULL REFERENCES search_queries(id) ON DELETE CASCADE,
  translated_queries_json TEXT NOT NULL,
  provider_status_json TEXT NOT NULL,  -- status, jumlah hasil, error per provider
  result_count INTEGER NOT NULL,
  snapshot_ref TEXT,                   -- pointer snapshot di engine.db (jika diizinkan lisensi)
  started_at TEXT NOT NULL, finished_at TEXT
);

-- Implementasi Phase 5 (migrasi v3) menyederhanakan desain ini; lihat catatan "Deviasi Phase 5" di §5.
CREATE TABLE verification_jobs (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES research_projects(id) ON DELETE CASCADE,
  document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
  pipeline_version TEXT NOT NULL,      -- mis. hcv-rag@0.1.0
  config_json TEXT NOT NULL,           -- threshold, model ids+revision, providers, seed
  status TEXT NOT NULL,                -- queued|running|completed|failed|cancelled
  progress REAL NOT NULL DEFAULT 0,
  started_at TEXT, finished_at TEXT, error TEXT
);

CREATE TABLE verification_results (
  id TEXT PRIMARY KEY,
  job_id TEXT NOT NULL REFERENCES verification_jobs(id) ON DELETE CASCADE,
  citation_id TEXT NOT NULL REFERENCES citations(id) ON DELETE CASCADE,
  existence_status TEXT NOT NULL,      -- found|not_found|ambiguous
  metadata_status TEXT NOT NULL,       -- valid|mismatch|invalid_doi|unknown
  relevance_score REAL,                -- cosine, BUKAN bukti kebenaran
  nli_label TEXT, nli_probs_json TEXT,
  evidence_json TEXT,                  -- top-k evidence: text, source, doi, url, section, page, score, retrieved_at
  final_status TEXT NOT NULL CHECK (final_status IN
    ('supported','unsupported','contradictory','invalid_metadata','irrelevant_citation',
     'suspected_fabricated','unverified','insufficient_evidence')),
  confidence REAL, calibrated INTEGER NOT NULL DEFAULT 0,
  explanation TEXT NOT NULL, explanation_mode TEXT NOT NULL, -- template|rag:<model>
  model_versions_json TEXT NOT NULL,
  verified_at TEXT NOT NULL
);
CREATE INDEX ix_vr_job ON verification_results(job_id);
CREATE INDEX ix_vr_status ON verification_results(final_status);

CREATE TABLE hallucination_findings (
  id TEXT PRIMARY KEY,
  result_id TEXT NOT NULL REFERENCES verification_results(id) ON DELETE CASCADE,
  finding_type TEXT NOT NULL,          -- invalid_doi, incorrect_author, incorrect_year, incorrect_journal, duplicate_reference, citation_bibliography_mismatch, ...
  severity TEXT NOT NULL,              -- info|warning|critical
  detail_json TEXT NOT NULL
);

CREATE TABLE verification_reports (
  id TEXT PRIMARY KEY,
  job_id TEXT NOT NULL REFERENCES verification_jobs(id) ON DELETE CASCADE,
  format TEXT NOT NULL, stored_path TEXT NOT NULL, sha256 TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE bibliometric_results (
  id TEXT PRIMARY KEY,
  project_id TEXT REFERENCES research_projects(id) ON DELETE CASCADE,
  search_history_id TEXT REFERENCES search_history(id) ON DELETE SET NULL,
  scope_note TEXT NOT NULL,            -- "Dihitung dari N hasil pencarian ini, bukan keseluruhan karier"
  citation_source_provider TEXT NOT NULL,
  metrics_json TEXT NOT NULL,
  computed_at TEXT NOT NULL
);

CREATE TABLE model_registry (
  id TEXT PRIMARY KEY,                 -- 'nli-deberta-v3-base'
  task TEXT NOT NULL,                  -- nli|embedding|generative|rerank
  hf_repo TEXT NOT NULL, license TEXT NOT NULL, homepage TEXT
);
CREATE TABLE model_versions (
  id TEXT PRIMARY KEY,
  model_id TEXT NOT NULL REFERENCES model_registry(id) ON DELETE CASCADE,
  revision TEXT NOT NULL,              -- commit hash
  sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
  local_path TEXT, install_status TEXT NOT NULL,
  min_ram_mb INTEGER, compatibility_json TEXT
);

CREATE TABLE application_settings (
  key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL, actor TEXT NOT NULL DEFAULT 'local_user',
  action TEXT NOT NULL,                -- search.run, verify.start, provider.request, export.create, data.delete
  target TEXT, detail_json TEXT        -- tanpa secret; query yang dikirim ke provider dicatat di sini
);
CREATE INDEX ix_audit_at ON audit_logs(at);
```

## 4. DDL — engine.db (ringkas)

```sql
CREATE TABLE metadata_cache (
  cache_key TEXT PRIMARY KEY,          -- provider:search:sha256(terjemahan query + max + tingkat akses tanpa nilai secret)
  provider_id TEXT NOT NULL, request_json TEXT NOT NULL,
  response_json TEXT NOT NULL, http_status INTEGER NOT NULL,
  retrieved_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE INDEX ix_cache_exp ON metadata_cache(expires_at);

CREATE TABLE provider_health (
  provider_id TEXT NOT NULL, at TEXT NOT NULL,
  status TEXT NOT NULL, latency_ms INTEGER, http_status INTEGER, error_code TEXT,
  PRIMARY KEY (provider_id, at)
);

CREATE TABLE search_results (
  id TEXT PRIMARY KEY, search_run_id TEXT NOT NULL, provider_id TEXT NOT NULL,
  rank INTEGER NOT NULL, raw_json TEXT NOT NULL, normalized_json TEXT NOT NULL,
  retrieved_at TEXT NOT NULL
);

CREATE TABLE evidence_sources (
  id TEXT PRIMARY KEY, doi TEXT, url TEXT, source_type TEXT NOT NULL, -- abstract|pmc_oa|oa_pdf|user_doc
  license TEXT, sha256 TEXT, retrieved_at TEXT NOT NULL
);
CREATE TABLE evidence_chunks (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES evidence_sources(id) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL, section TEXT, page INTEGER, text TEXT NOT NULL,
  faiss_index TEXT NOT NULL, faiss_row INTEGER NOT NULL, embed_model_rev TEXT NOT NULL
);

CREATE TABLE semantic_scores (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL, claim_ref TEXT NOT NULL, target_ref TEXT NOT NULL,
  target_kind TEXT NOT NULL, score REAL NOT NULL, model_rev TEXT NOT NULL
);
CREATE TABLE nli_predictions (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL, claim_ref TEXT NOT NULL, chunk_id TEXT NOT NULL,
  p_entail REAL NOT NULL, p_neutral REAL NOT NULL, p_contra REAL NOT NULL, model_rev TEXT NOT NULL
);

CREATE TABLE experiment_runs (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, model_code TEXT NOT NULL, -- M1..M7, ablation tag
  dataset_id TEXT NOT NULL, dataset_version TEXT NOT NULL, split TEXT NOT NULL,
  config_json TEXT NOT NULL, seed INTEGER NOT NULL, git_commit TEXT NOT NULL,
  hardware_json TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL
);
CREATE TABLE experiment_results (
  run_id TEXT NOT NULL REFERENCES experiment_runs(id) ON DELETE CASCADE,
  metric TEXT NOT NULL, value REAL NOT NULL, ci_low REAL, ci_high REAL,
  PRIMARY KEY (run_id, metric)
);
```

## 5. Strategi Indeks, Migrasi, Integritas

- **Indeks:** foreign key, `doi`, `normalized_title`, `final_status`, waktu audit/cache.
- **Migrasi:** app.db via EF Core Migrations (dijalankan saat start setelah backup otomatis); engine.db via Alembic atau skrip versi sederhana `schema_version`.
- **Integritas:** `PRAGMA integrity_check` terjadwal (menu Settings → Database → Check); FK selalu ON.
- **Backup/restore:** salin `app.db` + `engine.db` + `files/` ke arsip `.cnbackup` (zip + manifest SHA-256). Backup otomatis sebelum migrasi/update.
- **Retensi:** cache metadata TTL default 7 hari (bisa diatur); log 90 hari; hasil verifikasi & dokumen disimpan sampai dihapus pengguna.
- **Penghapusan data:** "Hapus proyek" menghapus dokumen, hasil, evidence turunan, dan vektor terkait (re-build FAISS index atau tombstone).
- **Secret:** tidak ada kolom berisi nilai API key; hanya `secret_ref`.

### Deviasi Phase 5 (migrasi v3, `AppDatabase.cs`)

Yang diimplementasikan untuk alur verifikasi Desktop berbeda dari DDL target di §3, dengan alasan:

| Tabel | Implementasi | Alasan |
|---|---|---|
| `documents` | `format` (pdf/docx/txt/md) menggantikan `mime_type`; tanpa `language`, `parse_status`, `parser_version` | Parsing dilakukan engine pada saat verifikasi dan tidak disimpan; versi parser tercatat di hasil job. Berkas disimpan di `<engine data>/documents/<sha256>.<ext>`; dihapus dari disk hanya bila tidak dipakai proyek lain. |
| `verification_jobs` | Tambah `engine_job_id`, `method`, `total`, `done`, `counts_json`, `models_json`; `progress` diganti `done/total` | Riwayat menampilkan ringkasan tanpa memuat hasil; model `repo@commit` tercatat untuk reprodusibilitas. |
| `verification_results` | `result_json` (ItemResult lengkap dari engine) menggantikan kolom terpisah existence/metadata/nli/evidence; `citation_id` berupa ID sitasi engine (bukan FK `citations`); status `error` ditambahkan | Tabel `citations`/`references`/`scientific_claims` belum dibuat (hasil ekstraksi tidak dipersist), sehingga FK belum mungkin. Bukti, temuan, dan penjelasan tetap dapat ditinjau ulang offline dari `result_json`. `error` membedakan kegagalan teknis per item dari keputusan verifikasi. |
| `hallucination_findings`, `verification_reports` | Belum dibuat | Temuan ada di `result_json.result.decision.findings`; laporan dibuat ulang dari engine saat ekspor. |

Kolom terpisah dan tabel normalisasi akan ditambah bila Phase 6 membutuhkan query lintas hasil (mis. analisis galat per temuan).

### Migrasi v4 — `library_items` (pustaka referensi, redesign UI gelombang 2)

Target §3 memecah publikasi ke `publication_metadata`, `publication_identifiers`, `publication_sources`, `authors`, dan `publication_authors` (cache lintas proyek). Yang dibuat adalah satu tabel `library_items` per proyek:

| Kolom | Isi |
|---|---|
| `doi` | DOI ternormalisasi (huruf kecil, tanpa `https://doi.org/`); indeks unik `(project_id, doi)` bila tidak null |
| `authors_json`, `identifiers_json`, `sources_json`, `tags_json` | Larik/objek JSON |
| `citation_counts_json` | `[{provider, count, retrieved_at}]`, **satu entri per sumber**; tidak pernah dijumlahkan |
| `record_json` | Rekaman sumber pertama yang menambahkan publikasi (PublicationDto atau UnifiedRecord), untuk audit |
| `origin` | `search`, `import`, atau `author` |
| `collection`, `note` | Organisasi oleh pengguna |

Dedup saat menambah: DOI sama, atau (tanpa DOI) judul ternormalisasi sama dan tahun sama/kosong. Rekaman yang sudah ada digabung: sumber disatukan, jumlah sitasi per sumber diganti nilai yang lebih baru dari sumber yang sama, field kosong diisi; koleksi, tag, dan catatan pengguna tidak diubah. Alasan tabel tunggal: pustaka adalah pilihan pengguna per proyek (bukan cache), skala ribuan baris, dan seluruh analitik bibliometrik dihitung di memori. Normalisasi `authors` ditunda sampai disambiguasi penulis lintas proyek dibutuhkan.
