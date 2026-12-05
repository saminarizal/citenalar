# 01 — Product Overview

> Status: **Draft Phase 0** · Tanggal: 2026-12-05 · Pemilik: Tim CiteNalar
> Dokumen ini merangkum identitas produk sesuai Master Prompt v1.0 dan menandai temuan Phase 0 yang mempengaruhi identitas tersebut.

## 1. Identitas Produk

| Komponen | Nilai (Master Prompt) | Catatan Phase 0 |
|---|---|---|
| Nama produk | **CiteNalar** (keputusan D1, 2026-12-05) | "Cite" + "Nalar" (bahasa Indonesia: penalaran) — selaras dengan verifikasi berbasis NLI. Lihat ADR-0009 |
| Nama sebelumnya | VeriCite (nama kerja Phase 0) · CiteGuard AI | Keduanya tidak dipakai lagi pada identitas produk |
| Domain | https://citenalar.org *(usulan, mengikuti pola Master Prompt)* | Ketersediaan **belum diverifikasi**; cek di registrar sebelum dibeli |
| Tagline | Discover. Verify. Reason. | diubah pengguna 2026-12 (docs/27) |
| Kategori | Academic Search & AI Research Integrity Platform | — |
| Tipe aplikasi | Cross-platform desktop (Windows, macOS) | macOS Intel berisiko — lihat 03 §3 |
| Arsitektur | Internet-connected, local-first AI | — |
| Framework riset | HCV-RAG | Novelty perlu dipersempit — lihat 14 §8 |
| AI Gateway | Tidak ada (tanpa 9Router) | Menggantikan rancangan CiteGuard lama (VM + Docker + 9Router) |
| Distribusi | Website resmi + GitHub Releases | — |
| Repository | `citenalar` · namespace `CiteNalar` | — |

## 2. Deskripsi

CiteNalar adalah aplikasi desktop yang membantu mahasiswa, dosen, peneliti, reviewer, dan editor untuk:

1. **Mencari** literatur dari beberapa sumber akademik (multi-source, terinspirasi Publish or Perish).
2. **Memverifikasi** keberadaan dan metadata referensi (DOI, judul, penulis, tahun, venue).
3. **Mengukur relevansi** semantik antara klaim dan referensi.
4. **Menemukan bukti** (abstrak / full-text legal / dokumen pengguna) yang mendukung atau bertentangan.
5. **Mengklasifikasikan** dukungan bukti dengan NLI dan decision engine yang bisa abstain.
6. **Menjelaskan** keputusan secara terlacak (evidence, skor, model version, timestamp).

## 3. Visi & Misi

**Visi:** Develop a trusted academic research platform that enables researchers to discover scientific literature, verify citations, analyze evidence, and strengthen research integrity through artificial intelligence.

**Misi:** integritas riset; mengurangi halusinasi sitasi GenAI; mempermudah pencarian; verifikasi berbasis bukti; riset transparan & reproducible; privasi dokumen; aplikasi desktop global yang mudah dipakai.

## 4. Pengguna Sasaran (Persona)

| Persona | Kebutuhan utama | Modul utama |
|---|---|---|
| Mahasiswa S1/S2/S3 | Cek daftar pustaka sebelum submit; cari literatur | Verify, Search, Reports |
| Dosen / pembimbing | Memeriksa naskah bimbingan | Verify, Evidence, Reports |
| Reviewer / editor jurnal | Deteksi referensi fiktif & klaim tak didukung | Verify, Evidence, Intelligence |
| Peneliti bibliometrik | Pencarian multi-sumber, metrik, export | Search, Scholar, Analytics |
| Peneliti tesis (pemilik proyek) | Eksperimen, baseline, ablation | Lab |

## 5. Temuan Phase 0 yang Mempengaruhi Identitas

1. **Nama kerja "VeriCite" diganti menjadi "CiteNalar" (D1 diputuskan 2026-12-05).** Alasan penggantian:
   - VeriCite adalah layanan deteksi plagiarisme komersial (Indianapolis/Fishers, AS) yang **diakuisisi Turnitin pada Februari 2018**.
   - Preprint arXiv 2611.38957 (Liu, Zhou, Portet, Labbé — Univ. Grenoble Alpes, 28 Nov 2026) memperkenalkan **"VeriCite" sebagai taksonomi, dataset, dan benchmark verifikasi sitasi** — bidang yang sama dengan tesis ini. Benchmark tersebut tetap disebut "VeriCite (Liu et al.)" di dokumen ini karena kemungkinan dipakai sebagai dataset pembanding.
   - Pencarian web 2026-12-05 untuk "CiteNalar" tidak menemukan produk, paper, atau proyek bernama sama. **Ini bukan pemeriksaan merek resmi**; cek PDKI/DJKI, WIPO Global Brand Database, dan USPTO tetap dilakukan sebelum branding publik. Lihat **ADR-0009**.
2. **Pergeseran arsitektur dari CiteGuard AI.** Rancangan lama (Blazor/.NET 10 + FastAPI, Docker Compose di VM 2 vCPU/4 GB dengan 9Router) diganti desktop local-first tanpa gateway. Kode lama (jika ada) tidak dihapus tanpa persetujuan; keputusan migrasi = **D10**.

## 6. Ekosistem Modul

Search · Scholar · Verify · Evidence · Intelligence · Analytics · Workspace · Reports · Lab · AI Engine — seluruhnya di **satu aplikasi desktop** + satu proses AI Engine lokal (lihat 04).

## 7. Non-Goals (eksplisit)

- Bukan SaaS; website tidak memproses dokumen.
- Tidak melakukan scraping Google Scholar, CAPTCHA bypass, proxy rotation, atau paywall bypass.
- Tidak menyatakan klaim "salah" hanya karena bukti tidak ditemukan.
- Tidak menjumlahkan citation count lintas provider.

## Referensi

- Turnitin acquires VeriCite — https://www.edsurge.com/news/2018-02-20-turnitin-acquires-plagiarism-detection-competitor-vericite
- Liu et al., *How Are Citations Wrong?* (VeriCite taxonomy/dataset) — https://arxiv.org/html/2611.38957
- Celah.org (referensi distribusi) — https://celah.org/
