# 22 — Risk Assessment

> Skala: Probabilitas (P) & Dampak (D) 1–5; Skor = P×D. ≥15 merah, 8–14 kuning, ≤7 hijau.

| ID | Risiko | Kategori | P | D | Skor | Mitigasi | Pemilik |
|---|---|---|---|---|---|---|---|
| R01 | Konflik nama. Nama kerja "VeriCite" bentrok (Turnitin 2018; benchmark Liu et al. Nov 2026) dan **sudah diganti menjadi CiteNalar**. Sisa risiko: merek "CiteNalar" belum dicek resmi dan domain belum diamankan | Legal | 2 | 3 | 6 | Cek PDKI/DJKI, WIPO, USPTO; amankan `citenalar.org` + nama org GitHub sebelum branding publik | Pemilik |
| R02 | Novelty HCV-RAG tumpang tindih karya 2026 (CiteTracer, HALLMARK, SciCiteVal, RefVerifier, VeriCite-Liu) | Riset | 4 | 5 | **20** | SLR segera; persempit kontribusi (N1–N4); konsultasi pembimbing (D12) | Pemilik + pembimbing |
| R03 | macOS Intel tidak didukung PyTorch modern | Teknis | 5 | 2 | 10 | Drop / ONNX (D2) | Dev |
| R04 | Tidak ada Mac untuk uji → klaim dukungan macOS tak bisa dibuat | Teknis | 4 | 3 | 12 | Pinjam Mac / lab kampus; CI build saja sampai teruji | Pemilik |
| R05 | Windows code signing tidak tersedia (Artifact Signing geo-restricted) → peringatan SmartScreen | Distribusi | 4 | 3 | 12 | SignPath OSS / CA komersial / unsigned + panduan (D3) | Pemilik |
| R06 | Ukuran installer besar (PyTorch) | Teknis/UX | 4 | 3 | 12 | Runtime pack terpisah; ONNX opsional | Dev |
| R07 | Perubahan kebijakan/biaya API (OpenAlex usage pricing, S2 1 RPS) | Eksternal | 3 | 3 | 9 | Cache, snapshot CC0 untuk riset, abstraksi provider | Dev |
| R08 | Scopus entitlement tidak tersedia | Eksternal | 3 | 2 | 6 | Scopus opsional; provider lain | Pemilik |
| R09 | Akurasi NLI umum rendah di domain sains (angka, negasi, kondisi) | Riset | 4 | 4 | **16** | Evaluasi domain; error analysis; kandidat model sains; abstention | Dev |
| R10 | Anotasi manusia kurang/lambat; κ rendah | Riset | 4 | 4 | **16** | Ukuran realistis 800–1.500; pilot; guideline iteratif | Pemilik |
| R11 | Lisensi dependency bertentangan dengan Apache-2.0 | Legal | 2 | 3 | 6 | PyMuPDF diganti (ADR-0007); `pip-licenses` + `dotnet-project-licenses` di CI | Dev |
| R12 | Lisensi dataset (SciFact NC) membatasi distribusi | Legal | 3 | 2 | 6 | Riset saja; tidak dibundel | Dev |
| R13 | MAUI 10 EOS Mei 2027 | Teknis | 3 | 2 | 6 | Rencanakan upgrade MAUI 11 setelah rilis stabil terverifikasi | Dev |
| R14 | Kapasitas mesin dev (T470, 2 core, tanpa GPU) untuk eksperimen | Sumber daya | 3 | 3 | 9 | Model base; batching; komputasi kampus/Colab untuk eksperimen berat (bukan untuk produk) | Pemilik |
| R15 | Scope creep (34 deliverable) vs waktu tesis | Manajemen | 5 | 4 | **20** | MVP ketat; Phase gate; deliverable produksi (website/installer publik) bisa setelah sidang | Pemilik |
| R16 | Kebocoran dokumen pengguna ke API eksternal | Keamanan | 2 | 5 | 10 | Consent per aksi; tidak ada upload full-text default; audit log | Dev |
| R17 | Prompt injection via dokumen pada mode RAG | Keamanan | 3 | 3 | 9 | Keputusan deterministik; verifikasi output; mode RAG opsional | Dev |
| R18 | Pemblokiran IP karena pelanggaran rate limit | Eksternal | 2 | 3 | 6 | Rate limiter konservatif; backoff; patuh header | Dev |
| R19 | Ketergantungan WebView2/WebKit | Teknis | 2 | 3 | 6 | Bootstrap WebView2 di installer | Dev |
| R20 | Model lisensi tidak mengizinkan redistribusi | Legal | 2 | 3 | 6 | Unduh dari HF oleh pengguna; registry lisensi | Dev |
| R21 | Konflik OpenMP (duplikat libomp) antara torch dan faiss-cpu di macOS arm64 → proses crash | Teknis | 5 | 4 | **20** | D13: VectorIndex abstraction (exact search torch/numpy untuk korpus per job) atau FAISS di worker terpisah; KMP_DUPLICATE_LIB_OK ditolak | Dev |
| R22 | Process.Start untuk menjalankan engine dari aplikasi Mac Catalyst belum terbukti | Teknis | 3 | 4 | 12 | Uji di Mac fisik; alternatif helper launcher native | Dev |
| R23 | Workload MAUI terikat versi Xcode spesifik; runner/Xcode berubah cepat | Teknis | 4 | 2 | 8 | Pemilihan Xcode otomatis di CI; pin workload set saat rilis | Dev |
| R24 | Cakupan lookup DOI berbeda antar-provider (mis. S2 404 untuk 10.1038/nature14539) → salah tafsir "tidak ditemukan" sebagai fabricated | Riset | 5 | 4 | **20** | Lookup multi-sumber; not-found di satu sumber = abstain/unverified, bukan fabricated; probe koneksi generik | Dev |
| R25 | Biaya kuota OpenAlex: pencarian `search` $1/1.000 panggilan vs $0,10 untuk list+filter; kredit gratis $1/hari per key | Operasional | 3 | 2 | 6 | Cache 7 hari; paging cursor; tampilkan sisa kuota di Test Connection | Dev |
| R26 | Filter OpenAlex `title.search` dinyatakan deprecated (masih berfungsi) | Teknis | 3 | 2 | 6 | Live test mingguan; ganti ke parameter pencarian per-field saat dihapus | Dev |
| R27 | Filter pasca-ambil (NOT/ISSN/nama jurnal di Crossref/S2/OpenAlex) mengurangi jumlah hasil di bawah batas per sumber dan hanya memeriksa judul/abstrak | Riset | 4 | 2 | 8 | Selalu ditampilkan sebagai peringatan + jumlah yang dibuang; gunakan sumber dengan boolean penuh (PubMed/Scopus) untuk query ketat | Dev |
| R28 | Model NLI & embedding default berbahasa Inggris → klaim berbahasa Indonesia (N4) tidak didukung secara andal | Riset | 4 | 4 | **16** | Ukur di DS-ID; evaluasi model multibahasa sebelum klaim N4; UI memberi peringatan bahasa | Dev/Peneliti |
| R29 | Evidence MVP hanya abstrak (+ dokumen pengguna): banyak klaim tak bisa dinilai → abstain tinggi | Riset | 5 | 3 | 15 | Full-text OA legal (PMC OA, openAccessPdf) Phase berikut; laporkan coverage/abstain | Dev |
| R30 | Heuristik ekstraksi (D11) gagal pada format daftar pustaka tak lazim / PDF dua kolom | Teknis | 4 | 3 | 12 | Ukur akurasi ekstraksi di Lab; UI tinjau & edit mapping (CN-033) | Dev |
| R31 | Lisensi data SciFact (dicatat CC BY-NC 2.0) membatasi penggunaan komersial | Legal | 2 | 2 | 4 | Hanya untuk evaluasi riset; data tidak didistribusikan di repo | Peneliti |

## Top-5 untuk ditangani sebelum Phase 1
1. R02 Novelty → SLR cepat (2–3 minggu) paralel Phase 1.
2. R15 Scope → setujui MVP (dokumen ini).
3. R01 Nama → ✅ diputuskan (CiteNalar); sisa: cek merek & domain sebelum branding publik.
4. R09/R10 → putuskan domain dataset & anotator (D8).
5. R04/R05 → akses Mac & jalur signing (D3/D4).
