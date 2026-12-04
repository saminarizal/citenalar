# 21 — Product Backlog

> Status: Draft Phase 0 · Format: Epic → User Story (ID, prioritas MoSCoW untuk MVP, estimasi story point kasar, acceptance criteria).

## EPIC-01 Foundation
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-001 | Sebagai pengembang, saya ingin monorepo dengan struktur §40 dan CI build agar setiap commit tervalidasi | Must | 5 |
| CN-002 | Spike MAUI Blazor Hybrid + MudBlazor 9 di Windows & Mac Catalyst | Must | 5 |
| CN-003 | Spike engine spawn + handshake + token + shutdown | Must | 5 |
| CN-004 | Spike runtime Python terbundel + import torch/faiss di Win x64 & macOS arm64 | Must | 8 |

AC CN-003: *Given* app dijalankan, *When* engine start, *Then* engine hanya listen di 127.0.0.1, request tanpa token mendapat 401, dan engine berhenti ≤5 s setelah app ditutup.

## EPIC-02 Providers
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-010 | BaseAcademicProvider + capability matrix + status | Must | 5 |
| CN-011 | Crossref provider (polite pool, rate limit resmi) | Must | 5 |
| CN-012 | OpenAlex provider (API key, budget display) | Must | 5 |
| CN-013 | PubMed provider (tool/email/key) | Must | 5 |
| CN-014 | Semantic Scholar provider (batch, 1 RPS) | Must | 5 |
| CN-015 | Scopus provider (key, insttoken, error 400/401/403/404/429) | Should (MVP, D5) | 8 |
| CN-016 | Google Scholar browser-assisted + import | Must | 3 |
| CN-017 | Import BibTeX/RIS/CSV/JSON | Must | 5 |
| CN-018 | Import Excel/EndNote XML/PoP/Scopus/Zotero/Mendeley | Could | 8 |
| CN-019 | Academic API Settings UI + SecureStorage + Test Connection | Must | 5 |

AC CN-012: *Given* key OpenAlex tidak diisi, *When* pengguna memilih OpenAlex, *Then* status "Not Configured" dan tautan cara membuat key tampil; *Given* key valid, *When* Test Connection, *Then* sisa budget harian dari `/rate-limit` ditampilkan.

## EPIC-03 Search
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-020 | Query AST + translator (Crossref, OpenAlex, PubMed, S2) dengan warnings | Must | 8 |
| CN-021 | Orchestrator paralel + cancel + partial results | Must | 8 |
| CN-022 | Normalisasi + provenance per field | Must | 5 |
| CN-023 | Dedup bertingkat + resolusi konflik | Must | 8 |
| CN-024 | Results grid + aksi | Must | 8 |
| CN-025 | Search history save/re-run/delete | Must | 3 |
| CN-026 | Snapshot & compare | Could | 5 |

AC CN-023: *Given* dua record berjudul identik tetapi DOI berbeda, *When* dedup, *Then* keduanya **tidak** digabung dan ditandai "possible duplicate" untuk ditinjau.

## EPIC-04 Documents & Extraction
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-030 | Import & parse PDF/DOCX/TXT/MD | Must | 8 |
| CN-031 | Ekstraksi sitasi in-text (numerik & author-year) | Must | 8 |
| CN-032 | Ekstraksi bibliografi + parsing entri | Must | 8 |
| CN-033 | UI tinjau & edit mapping | Must | 5 |

## EPIC-05 HCV-RAG
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-040 | Metadata verification multi-source + skor per field | Must | 8 |
| CN-041 | Semantic similarity | Must | 3 |
| CN-042 | Evidence acquisition (abstrak, PMC OA, OA PDF, dokumen pengguna) | Must | 8 |
| CN-043 | Hybrid retrieval BM25+FAISS+RRF | Must | 5 |
| CN-044 | NLI + agregasi | Must | 5 |
| CN-045 | Decision engine + abstention + indikator fabrikasi | Must | 8 |
| CN-046 | Template explanation | Must | 3 |
| CN-047 | RAG explanation lokal + verifikasi pasca-generasi | Could | 8 |
| CN-048 | Kalibrasi confidence | Should | 5 |

AC CN-045: *Given* referensi tidak ditemukan di semua provider dan hanya 1 indikator fabrikasi, *When* diputuskan, *Then* status = UNVERIFIED (bukan SUSPECTED_FABRICATED) dan finding dicatat.

## EPIC-06 Evidence Explorer & Reports
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-050 | Evidence panel lengkap (Stage 8) | Must | 8 |
| CN-051 | Laporan PDF + CSV/JSON | Must | 5 |
| CN-052 | Export BibTeX/RIS/CSV/JSON | Must | 3 |

## EPIC-07 Analytics
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-060 | Metrik h/g/i10 + distribusi dengan scope note | Must | 5 |
| CN-061 | Chart tren & distribusi | Should | 5 |

AC CN-060: *Given* hasil pencarian 37 publikasi seorang penulis, *When* h-index dihitung, *Then* label menyatakan "h-index dari 37 publikasi pada result set ini (sumber sitasi: OpenAlex, diambil <tanggal>)".

## EPIC-08 Lab
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-070 | Dataset registry & versioning | Must (riset) | 5 |
| CN-071 | Runner M1–M3, M6, M7 | Must (riset) | 8 |
| CN-072 | Runner M4, M5 | Should (D7) | 5 |
| CN-073 | Metrik + signifikansi + confusion matrix + export | Must (riset) | 8 |
| CN-074 | Ablation & provider ablation | Must (riset) | 5 |

## EPIC-09 System
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-080 | Model management (unduh, checksum, hapus) | Must | 5 |
| CN-081 | Dashboard data aktual | Must | 5 |
| CN-082 | Offline mode | Must | 3 |
| CN-083 | Audit log + panel transparansi | Must | 3 |
| CN-084 | i18n ID/EN + theme | Must | 5 |
| CN-085 | Updater | Should | 8 |
| CN-086 | Backup/restore | Should | 3 |

## EPIC-10 Distribution & Website
| ID | Story | MoSCoW | SP |
|---|---|---|---|
| CN-090 | Installer Windows x64 | Must | 5 |
| CN-091 | DMG arm64 + notarization | Must (D4) | 8 |
| CN-092 | Website + download center (GitHub Releases) | Must | 8 |
| CN-093 | Dokumentasi pengguna | Must | 5 |
