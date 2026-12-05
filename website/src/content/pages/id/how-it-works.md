---
title: Cara kerja
description: Tahapan HCV-RAG yang dijalankan CiteNalar untuk setiap sitasi, dan aturan yang menentukan statusnya.
---

CiteNalar memisahkan dua pertanyaan yang sering tercampur:

1. Apakah referensi yang dikutip **ada** dan metadatanya benar?
2. Apakah referensi itu **mendukung** kalimat yang mengutipnya?

Referensi bisa nyata tetapi tidak mendukung klaim. Sebaliknya, referensi dengan tahun yang keliru bisa saja mendukung klaim. Karena itu keduanya dinilai terpisah, lalu digabung oleh aturan keputusan yang dapat dibaca.

## Tahapan

1. **Pemrosesan dokumen.** Naskah diurai menjadi bagian dan kalimat. Sitasi di teks dikenali dan daftar pustaka dipecah per entri, lalu keduanya dipetakan. Anda meninjau dan mengoreksi pemetaan ini sebelum verifikasi dimulai.
2. **Verifikasi metadata.** Setiap referensi dicari lewat DOI. Bila tidak ada DOI, pencarian memakai judul (pencocokan *fuzzy*) di sumber yang Anda pilih. Field yang dikutip dibandingkan dengan rekaman yang ditemukan, lalu setiap ketidakcocokan diberi tingkat keparahan.
3. **Relevansi semantik.** Kemiripan makna antara klaim dan judul serta abstrak referensi. Kemiripan dipakai untuk menyaring sitasi yang tidak relevan, **bukan** sebagai bukti kebenaran.
4. **Retrieval bukti.** Abstrak referensi dipecah menjadi potongan. Potongan paling relevan dipilih dengan BM25 dan pencarian vektor, lalu digabung dengan *reciprocal rank fusion*.
5. **Natural Language Inference.** Untuk setiap potongan bukti, model NLI menilai apakah potongan itu mengimplikasikan, netral terhadap, atau bertentangan dengan klaim.
6. **Penjelasan.** Teks penjelasan disusun dari templat tetap, hanya memakai bukti yang benar-benar ditemukan.
7. **Mesin keputusan.** Aturan berurutan menggabungkan semua sinyal menjadi satu dari delapan status, termasuk pilihan untuk abstain.

## Indikator fabrikasi

Status *Diduga fabrikasi* butuh minimal dua indikator independen, dengan sedikitnya satu indikator kuat:

| Indikator | Arti |
|---|---|
| I1 | DOI tidak ditemukan di sumber yang menjawab |
| I2 | DOI menunjuk ke karya lain dengan judul berbeda |
| I3 | Judul tidak ditemukan di minimal dua sumber |
| I6 | Pola yang tidak mungkin, misalnya tahun di masa depan (indikator lemah) |

Satu indikator saja menghasilkan *Tidak terverifikasi*, bukan tuduhan. Ketidakhadiran baru dihitung sebagai indikator bila minimal dua sumber benar-benar menjawab. Sumber yang gagal atau tidak dikonfigurasi tidak dihitung sebagai "tidak ditemukan". Indikator I4 (konsistensi penulis–venue–tahun) dan I5 (registri jurnal) belum diimplementasikan.

## Metode

Di aplikasi Anda bisa memilih:

- **Metadata saja (M1).** Cepat, tanpa model AI. Menjawab pertanyaan pertama saja.
- **HCV-RAG penuh (M7).** Metadata, retrieval, dan NLI. Butuh komponen AI dan kedua model terpasang.

Metode pembanding lain (kemiripan TF-IDF, kemiripan embedding, NLI tanpa retrieval) tersedia di modul riset untuk evaluasi, tidak di aplikasi.

## Batasan yang perlu Anda ketahui

- Bukti terbatas pada abstrak referensi. Klaim yang hanya didukung isi teks lengkap bisa berakhir *Bukti tidak cukup*.
- Model NLI lemah pada angka, negasi, dan kondisi eksperimen, serta dilatih pada teks umum berbahasa Inggris.
- Ambang keputusan saat ini masih sementara dan belum dikalibrasi. Semua keputusan diberi tanda itu.
- Hasil CiteNalar adalah bantuan pemeriksaan. Keputusan akhir tetap pada Anda.
