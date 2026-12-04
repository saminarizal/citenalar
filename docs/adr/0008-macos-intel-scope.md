# ADR-0008: Ruang lingkup macOS Intel (x64)

- Status: **Accepted** (D2) · Tanggal: 2026-12-05

## Konteks
PyTorch berhenti merilis wheel macOS x86_64 setelah 2.2.x; Anaconda men-deprecate build osx-64 sejak 15 Aug 2025; GitHub Actions memensiunkan `macos-13` (Intel) pada 4 Des 2025, dengan `macos-15-intel` sebagai image Intel terakhir (sekitar s.d. Agustus 2027).

## Rekomendasi
MVP & v1: **macOS Apple Silicon saja**. macOS Intel ditandai "tidak didukung" di website. Evaluasi ulang hanya jika ONNX Runtime (atau runtime lain) terbukti tersedia & lulus uji untuk x86_64.

## Konsekuensi
− Pengguna Mac Intel tidak terlayani (ceruk yang menyusut).
+ Menghindari pin PyTorch usang dan biaya CI/uji tambahan.
