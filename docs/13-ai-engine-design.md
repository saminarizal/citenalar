# 13 — AI Engine Design

> Status: Draft Phase 0 · Bahasa: Python 3.12 · Framework: FastAPI · Lokasi: `ai-engine/`

## 1. Modul & Tanggung Jawab

| Modul | Isi | Catatan |
|---|---|---|
| `api/` | Router FastAPI v1, middleware auth/host-check, SSE | |
| `core/` | Job manager (asyncio), config, logging, error codes | Job state di memori + snapshot di engine.db |
| `academic_retrieval/providers/` | `BaseAcademicProvider` + 7 implementasi | Lihat §2 |
| `academic_retrieval/orchestrator/` | Fan-out paralel, partial results, cancel | |
| `academic_retrieval/query_translator/` | AST query → sintaks per provider | §3 |
| `academic_retrieval/metadata_normalizer/` | Unified Publication Model + provenance | |
| `academic_retrieval/deduplication/` | DOI → ID map → normalized title+author+year → (opsional) embedding | Tidak menggabungkan hanya karena judul mirip |
| `academic_retrieval/rate_limiter/` | Token bucket + semaphore konkurensi per provider/endpoint | Baca header `Retry-After`, `X-RateLimit-*` |
| `academic_retrieval/provider_health/` | Circuit breaker (closed/open/half-open) | |
| `academic_retrieval/cache/` | TTL cache di engine.db | |
| `document_processing/` | PDF/DOCX/TXT/MD → sections, sentences | PDF: pypdfium2 (teks/halaman) + pdfminer.six (layout) — ADR-0007 |
| `citation_extraction/` | Marker in-text (numerik, author-year), bibliografi, mapping | §4 |
| `metadata_verification/` | Field matching & cross-source comparison | |
| `semantic_verification/` | Embedding + cosine | |
| `hybrid_retrieval/` + `evidence_retrieval/` | BM25 + FAISS + RRF + rerank opsional | |
| `nli/` | DeBERTa NLI; agregasi multi-chunk | |
| `rag/` | Generative explanation via LLM lokal (opsional) | |
| `decision_engine/` | Aturan + threshold + abstention | 14 §5 |
| `explainability/` | Template explanation, evidence trace | |
| `bibliometrics/` | h, g, i10, distribusi | |
| `model_management/` | Unduh, checksum, registry, device select | |
| `reporting/` | PDF (mis. WeasyPrint/ReportLab ❓lisensi), CSV, JSON | |
| `lab/` | Dataset registry, runner M1–M7, metrik | |

### Status implementasi (Phase 4, 2026-12-05)
| Modul | Status |
|---|---|
| `document_processing`, `citation_extraction`, `metadata_verification`, `decision_engine`, `explainability` | ✅ 4a |
| `model_management`, `semantic_verification`, `evidence_retrieval`, `hybrid_retrieval` (BM25 + ExactVectorIndex + RRF, tanpa FAISS — ADR-0011), `nli`, `pipeline` (M1/M2/M3/M6/M7) | ✅ 4b |
| `lab` (validate/snapshot/run/tune/metrics/compare, adaptor SciFact) — panduan di docs/24 | ✅ 4c |
| Full-text OA (PMC OA, `openAccessPdf`), reranker cross-encoder, `rag` (penjelasan generatif), job verifikasi dokumen, kalibrasi (CN-048), M4/M5 | ⏳ belum |

## 2. Provider Interface

```python
class ProviderCapability(StrEnum):
    SEARCH = "search"; BY_DOI = "by_doi"; BY_TITLE = "by_title"; BY_AUTHOR = "by_author"
    KEYWORDS = "keywords"; YEAR_FILTER = "year_filter"; METADATA = "metadata"; ABSTRACT = "abstract"
    AUTHOR_INFO = "author_info"; CITATIONS = "citations"; REFERENCES = "references"
    RELATED = "related"; FULLTEXT_AVAIL = "fulltext_availability"; OA_STATUS = "oa_status"
    TEST_CONNECTION = "test_connection"

class BaseAcademicProvider(ABC):
    id: str
    access_mode: Literal["api", "manual_import", "extension"]
    capabilities: frozenset[ProviderCapability]

    @abstractmethod
    async def search(self, q: TranslatedQuery, limit: int, ctx: RequestContext) -> AsyncIterator[RawRecord]: ...
    async def get_by_doi(self, dois: list[str], ctx: RequestContext) -> list[RawRecord]: ...   # opsional per capability
    @abstractmethod
    def normalize(self, raw: RawRecord) -> Publication: ...
    async def test_connection(self, ctx: RequestContext) -> ConnectionResult: ...
```

Memanggil metode yang tidak ada di `capabilities` → `QUERY_UNSUPPORTED` (bukan diam-diam kosong).

## 3. Query Translator
- Parser input (Advanced builder / string ber-operator) → AST: `And/Or/Not(Field(name, value, exact))`.
- Renderer per provider, contoh:
  - Scopus: `TITLE-ABS-KEY("citation hallucination") AND PUBYEAR > 2019`
  - PubMed: `"citation hallucination"[tiab] AND 2020:2026[dp]`
  - Crossref: `query.bibliographic=…&filter=from-pub-date:2020` (boolean tidak didukung → AND diterjemahkan sebagai gabungan term, NOT → filter pasca-ambil dan **ditandai** di UI)
  - OpenAlex: `search=…&filter=publication_year:2020-2026`
  - S2: `query=…&year=2020-2026`
- Setiap degradasi semantik (operator tak didukung) dicatat di `translation_warnings`.
- **Implementasi Phase 3** (`academic_retrieval/query_translator`), sintaks dicek ke dokumentasi resmi 2026-12-05:
  - PubMed & Scopus: boolean penuh; `NOT` biner (`A NOT B` / `A AND NOT B`); `OR NOT` → provider dilewati dengan alasan.
  - OpenAlex: boolean di parameter `search` (AND/OR/NOT huruf besar, frasa); `title:` → filter `title.search` (dinyatakan *deprecated* tapi masih berlaku — R26); `author:` → resolusi dua langkah via `/authors`; ISSN → `primary_location.source.issn`.
  - Crossref: tanpa boolean → semua kata positif ke `query.bibliographic`, `author:` ke `query.author`, OR/frasa → peringatan, NOT → filter pasca-ambil (judul + abstrak bila ada).
  - Semantic Scholar `/paper/search`: teks polos saja; kata bertanda hubung tidak menghasilkan apa pun → diganti spasi; NOT dan ISSN → filter pasca-ambil; tanpa kata kunci → dilewati.
  - Query hanya berisi pengecualian ditolak (400). DOI/PMID → lookup identifier, kriteria lain diabaikan dengan peringatan.

## 4. Citation Extraction (MVP)
- Deteksi gaya: numerik `[n]`, `[n–m]`, superscript (heuristik PDF), author-year `(Smith et al., 2020)`.
- Bagian referensi: deteksi heading ("References", "Daftar Pustaka", "Bibliography"); split entri via heuristik indentasi/penomoran.
- Parsing entri: regex DOI + heuristik Python (D11). GROBID hanya sebagai pembanding opsional di Lab, tidak dibundel di produk.
- Mapping numerik → index; author-year → fuzzy (nama belakang + tahun) dengan status `ambiguous` bila >1 kandidat.

## 5. Model & Device
- Default MVP: embedding kecil (mis. all-MiniLM-L6-v2 ❓lisensi) + NLI `DeBERTa-v3-base-mnli-fever-anli` (MIT). Alternatif sains (SPECTER2/SciNCL) dievaluasi di Lab.
- Device: CUDA (Windows, bila tersedia) → MPS (Apple Silicon) → CPU. `torch.set_num_threads` disesuaikan jumlah core.
- Batching NLI; truncation premis 512 token dengan sliding window per chunk; agregasi max-entail/max-contra.
- Determinisme: seed, `torch.use_deterministic_algorithms(True)` di Lab bila memungkinkan; catat versi library.

## 6. Performa (target awal, diukur di Phase 4)
| Operasi | Target CPU 4-thread |
|---|---|
| Embedding 1.000 kalimat | ≤ 20 s |
| NLI 1 klaim × 10 chunk | ≤ 3 s |
| Parse PDF 20 halaman | ≤ 5 s |

## 7. Pengujian
Pytest unit (normalizer, dedup, translator, decision engine), contract test API, provider test (VCR-recorded **dan** live test terjadwal, dibedakan), golden-file test untuk extraction, regression set kecil untuk NLI.
