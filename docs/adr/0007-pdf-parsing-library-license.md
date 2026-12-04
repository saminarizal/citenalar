# ADR-0007: Library parsing PDF dan kompatibilitas lisensi

- Status: **Accepted — Opsi B** (D9: repo publik Apache-2.0; pypdfium2 + pdfminer.six; GROBID tidak dipakai di produk per D11) · Tanggal: 2026-12-05

## Konteks
Master Prompt mencantumkan PyMuPDF. PyMuPDF dilisensikan AGPL-3.0 atau komersial (Artifex) — verifikasi ulang di Phase 1. Mendistribusikan aplikasi yang membundel PyMuPDF di bawah lisensi permisif berpotensi melanggar AGPL.

## Opsi
| Opsi | Lisensi repo | Catatan |
|---|---|---|
| A. PyMuPDF + repo AGPL-3.0 | AGPL | Kualitas ekstraksi baik; seluruh CiteNalar harus AGPL-compatible |
| B. pypdfium2 (+ pdfminer.six untuk layout) | MIT/Apache | Mengganti teknologi di Master Prompt → butuh persetujuan |
| C. PyMuPDF lisensi komersial | bebas | Biaya |
| D. GROBID (Apache-2.0, Java) untuk referensi + pypdfium2 untuk teks | MIT/Apache | Akurasi referensi tinggi; menambah runtime Java (D11) |

## Rekomendasi
B (atau B+D) bila CiteNalar ingin MIT/Apache; A bila pemilik setuju AGPL.
