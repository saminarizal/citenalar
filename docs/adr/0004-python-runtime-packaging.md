# ADR-0004: Packaging Python AI Engine sebagai runtime terbundel + pack terpisah

- Status: **Accepted** (D6: PyTorch untuk MVP; ONNX Runtime dievaluasi Phase 7) · Tanggal: 2026-12-05

## Konteks
Pengguna tidak boleh menginstal Python manual (Master Prompt §37). Bundle dengan PyTorch dapat mencapai ratusan MB hingga >1 GB.

## Keputusan
- CPython standalone (python-build-standalone, dipin + SHA-256) + `uv sync --frozen` ke folder relocatable.
- Installer utama: app .NET + Python + **core pack** (FastAPI, httpx, parser, BM25).
- **ML pack** (torch, transformers, sentence-transformers, faiss) dan model diunduh saat first-run, diverifikasi SHA-256 + signature. Tersedia juga "offline full installer" opsional.

## Konsekuensi
+ Installer awal lebih kecil; update ML pack independen.
− First-run butuh internet; perlu UI unduhan yang jelas.
− macOS: setiap `.so/.dylib` harus ditandatangani & dinotarisasi.

## Alternatif
PyInstaller one-dir (hook torch rumit), Nuitka (build lama), ONNX Runtime untuk inferensi produksi (lebih kecil, tetapi mengubah stack → butuh persetujuan; lihat D6).

## Implementasi Phase 7 (2026-12-05)
- `scripts/engine/build_engine.py`: CPython 3.12.13 dari python-build-standalone lewat `uv python install` (checksum diverifikasi uv), dependensi inti dari `uv.lock` dengan `--require-hashes`, kode `app/` tanpa `lab`/`spike`. Tcl/Tk, pip, dan test stdlib dibuang. Manifest `engine-manifest.json` memuat cara menjalankan, daftar paket + lisensi, ukuran, dan `files.sha256`.
- ML pack = paket extra `ml` dikurangi core, **tanpa FAISS** (produk memakai ExactVectorIndex, ADR-0011). Dipasang ke `engine-ml/site-packages` dan dimuat dengan `--ml-site`.
- Engine dijalankan dengan `-E -s -B`: abaikan variabel `PYTHON*` dan site pengguna, dan jangan menulis `.pyc` saat berjalan (bundle macOS tetap tersegel). Bytecode sudah dikompilasi saat build.
- **Deviasi sementara:** ML pack belum diunduh saat first-run, karena hosting rilis publik butuh persetujuan (Phase 9). Untuk sementara ML pack ikut di dalam installer: komponen opsional di Windows, dan di dalam `.app` di macOS. Unduhan terpisah + verifikasi signature tetap menjadi target.
- ONNX Runtime belum dievaluasi. Ukuran ML pack (±1 GB terurai) menjadi alasan utama untuk mengevaluasinya.
