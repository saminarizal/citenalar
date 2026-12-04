# ADR-0010: Decision engine deterministik; LLM hanya untuk penjelasan opsional

- Status: **Accepted** (D7: LLM lokal via Ollama untuk M4/M5 & RAG explanation) · Tanggal: 2026-12-05

## Konteks
Fungsi verifikasi utama tidak boleh bergantung pada LLM berbayar (Master Prompt §6.5) dan harus transparan, reproducible, bebas referensi fiktif.

## Keputusan
- Status final diputuskan oleh aturan + threshold (dari validation set) atas sinyal metadata, similarity, retrieval, NLI.
- Explanation default berbasis template. Mode RAG generatif (LLM lokal via Ollama, opsional) hanya merangkum evidence; setiap DOI/judul di output yang tidak ada di evidence set dibuang; tidak dapat mengubah status.
- M4/M5 (LLM-based) tetap ada sebagai **baseline eksperimen**, bukan jalur produk default.

## Konsekuensi
+ Reproducible, murah, offline-capable, mudah diaudit.
− Kemungkinan kalah akurasi dari LLM besar pada kasus nuansa → justru menjadi pertanyaan riset (N1).
