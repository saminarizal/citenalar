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
