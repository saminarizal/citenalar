# ADR-0002: Integrasi provider akademik di AI Engine (Python)

- Status: **Proposed** · Tanggal: 2026-12-05

## Konteks
Master Prompt §40 menempatkan `academic_retrieval/providers/` di `ai-engine/`. Pipeline HCV-RAG (S2 metadata verification) dan Lab eksperimen memakai provider yang sama.

## Keputusan
Seluruh komunikasi ke provider akademik, orkestrasi, normalisasi, dedup, dan cache dilakukan di Python. .NET memanggil via API lokal.

## Konsekuensi
+ Satu implementasi untuk produk dan eksperimen tesis → reproducibility.
+ Ekosistem Python kaya (parser BibTeX/RIS, pyalex, Bio.Entrez) — tetap ditulis sendiri/dibungkus untuk kontrol rate limit.
− Pencarian butuh engine berjalan (engine juga ringan tanpa model ML: core pack).
− Credential harus diteruskan .NET → engine (memori saja).
