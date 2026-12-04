# ADR-0011: Abstraksi VectorIndex — exact search torch/numpy untuk produk, FAISS untuk Lab

- Status: **Accepted** (D13, 2026-12-05 — opsi rekomendasi; dapat ditinjau ulang)
- Konteks bukti: Phase 1 spike CI (docs/phase1-report.md §2, B5)

## Konteks
Di macOS arm64, wheel PyPI `torch` dan `faiss-cpu` masing-masing membawa `libomp`. Memuat keduanya dalam satu proses menghentikan proses (OMP Error #15). Masing-masing lulus bila dimuat sendiri; di Windows keduanya berjalan dalam satu proses. Workaround `KMP_DUPLICATE_LIB_OK=TRUE` ditolak karena OpenMP sendiri memperingatkan crash/hasil salah.

Ukuran korpus evidence per job verifikasi kecil (abstrak + full-text OA dari puluhan–ratusan referensi → ribuan chunk), sehingga exact search (perkalian matriks) cukup cepat dan bahkan lebih akurat dari ANN.

## Keputusan
1. `hybrid_retrieval` bergantung pada interface `VectorIndex` (add, search top-k, save/load, info backend).
2. Backend produk default: **`ExactVectorIndex`** (numpy/torch, cosine via inner product pada vektor ternormalisasi) — tersedia di semua OS.
3. Backend **`FaissVectorIndex`** tersedia untuk Lab/korpus besar di Windows/Linux; tidak dimuat di macOS arm64 dalam proses yang sama dengan torch.
4. Hasil eksperimen tesis mencatat backend indeks (`hardware_json`/`config_json`); perbandingan backend dilaporkan bila keduanya dipakai.

## Konsekuensi
+ Produk berjalan konsisten di Windows & macOS tanpa konflik native.
+ Exact search = baseline retrieval yang deterministik.
− Master Prompt menyebut FAISS: FAISS tetap dipakai (Lab), namun bukan jalur produk default di macOS — dicatat sebagai deviasi yang disetujui.
− Bila korpus produk membesar (>~10⁵ chunk), perlu ANN: opsi FAISS di worker terpisah (ADR baru).
