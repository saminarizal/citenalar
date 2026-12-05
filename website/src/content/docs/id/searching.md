---
title: Mencari literatur
description: Menyusun kueri, membaca hasil gabungan, dan memahami peringatan per sumber.
order: 2
---

## Sintaks kueri

| Tulis | Artinya |
|---|---|
| `citation verification` | kedua kata (AND) |
| `nli OR entailment` | salah satu |
| `hallucination NOT image` atau `-image` | kecualikan |
| `"retrieval augmented generation"` | frasa eksak |
| `title:"fact checking"` | hanya di judul |
| `author:"Santos"` | penulis |
| `(llm OR "language model") AND citation` | pengelompokan |

Filter tambahan tersedia di formulir pencarian: tahun, jurnal, ISSN, PMID, dan DOI.

## Peringatan per sumber

Tidak semua sumber memahami sintaks yang sama. Misalnya Crossref tidak mendukung operator boolean, dan Semantic Scholar hanya menerima teks polos. CiteNalar menerjemahkan kueri untuk setiap sumber dan menampilkan **peringatan** bila ada bagian yang tidak bisa dipenuhi. Contohnya filter yang diterapkan setelah hasil diambil, atau operator yang diubah menjadi kata kunci. Tidak ada bagian kueri yang dibuang diam-diam.

## Membaca hasil

- Hasil dari berbagai sumber **digabung**: satu baris per publikasi, dengan daftar sumber yang memuatnya.
- Bila CiteNalar ragu dua rekaman adalah publikasi yang sama (misalnya judul mirip tetapi DOI berbeda), keduanya tidak digabung, melainkan ditandai sebagai *kemungkinan duplikat*.
- **Jumlah sitasi** ditampilkan per sumber beserta tanggal pengambilannya. Angka dari sumber yang berbeda tidak dijumlahkan, karena tiap sumber menghitung dengan cara berbeda.
- Status tiap sumber (berhasil, gagal, kuota habis, tidak dikonfigurasi) ditampilkan terpisah. Kegagalan satu sumber tidak membatalkan pencarian.

## Riwayat dan cache

Pencarian tersimpan di **Riwayat pencarian**. Hasil dari sumber disimpan di cache selama 7 hari, sehingga mengulang pencarian tidak menghabiskan kuota. Anda dapat mematikan cache per pencarian.
