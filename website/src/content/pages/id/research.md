---
title: Riset HCV-RAG
description: Kerangka riset di balik CiteNalar, pertanyaan yang diuji, dan status evaluasinya.
---

CiteNalar dikembangkan sebagai bagian dari tesis magister tentang deteksi halusinasi sitasi. Halusinasi sitasi adalah referensi yang tidak ada, metadata yang salah, atau referensi nyata yang tidak mendukung klaim yang dikaitkan kepadanya. Masalah ini makin sering muncul sejak naskah ditulis dengan bantuan model bahasa.

## Kerangka

**HCV-RAG** (*Hybrid Citation Verification with Retrieval-Augmented Generation*) menggabungkan:

- verifikasi metadata dari beberapa sumber akademik,
- retrieval bukti hibrida (leksikal + vektor),
- Natural Language Inference untuk menilai dukungan,
- mesin keputusan berbasis aturan yang boleh abstain, dengan penjelasan yang dapat ditelusuri ke bukti.

Rincian tahapannya ada di [Cara kerja](/how-it-works/).

## Pertanyaan riset

1. Seberapa baik referensi yang tidak ada atau bermetadata salah dapat dideteksi otomatis?
2. Seberapa jauh kemiripan semantik membedakan sitasi yang relevan dari yang tidak?
3. Apakah gabungan metadata, retrieval hibrida, dan NLI lebih baik daripada masing-masing komponen?
4. Bagaimana HCV-RAG dibandingkan dengan baseline yang lebih sederhana?
5. Apakah memakai beberapa sumber metadata lebih baik daripada satu sumber?
6. Apakah setiap keputusan dapat dijelaskan dan ditelusuri ke buktinya?

## Data dan protokol

- **DS-META**: referensi jurnal nyata dari Crossref dan versi rusak yang dibuat terkontrol, untuk menguji deteksi metadata dan fabrikasi. Item sintetis dilaporkan terpisah dari item asli.
- **DS-SUPPORT**: pasangan klaim–referensi dari artikel akses terbuka, dilabeli oleh dua anotator independen dengan guideline tertulis. Kesepakatan diukur dengan κ Cohen dan α Krippendorff.
- **Benchmark eksternal**: SciFact, dipakai hanya sebagai pembanding untuk penilaian dukungan.
- Ambang hanya dipilih pada split validasi. Split uji dipakai sekali per konfigurasi akhir. Signifikansi diuji dengan McNemar + koreksi Holm, dengan interval kepercayaan bootstrap.

## Status

Perangkat evaluasi sudah selesai dan run pertama sudah dijalankan. **Hasil belum dipublikasikan**: anotasi DS-SUPPORT sedang berjalan, dan angka dari run awal masih diperiksa. Hasil akan ditampilkan di sini setelah evaluasi selesai dan ditinjau pembimbing, lengkap dengan interval kepercayaan dan batasannya.

Dokumen perencanaan riset terbuka di repositori: [kerangka HCV-RAG](https://github.com/saminarizal/citenalar/blob/main/docs/14-hcv-rag-framework.md), [rencana dataset](https://github.com/saminarizal/citenalar/blob/main/docs/15-dataset-plan.md), dan [rencana eksperimen](https://github.com/saminarizal/citenalar/blob/main/docs/16-research-experiment-plan.md).
