---
title: Arti status
description: Delapan status hasil verifikasi, kapan masing-masing diberikan, dan apa yang sebaiknya Anda lakukan.
order: 4
---

| Status | Kapan diberikan | Yang sebaiknya Anda lakukan |
|---|---|---|
| **Didukung** | Bukti dari abstrak mengimplikasikan klaim. | Tidak perlu tindakan. Tetap baca buktinya bila klaimnya penting. |
| **Tidak didukung** | Bukti membahas hal yang sama, tetapi tidak mendukung klaim seperti yang ditulis. | Periksa apakah klaim terlalu kuat atau terlalu umum dibanding sumbernya. |
| **Bertentangan** | Bukti menyatakan kebalikan klaim. | Baca sumbernya. Perbaiki klaim atau ganti referensinya. |
| **Metadata tidak valid** | Publikasinya ada, tetapi metadata yang dikutip salah berat, misalnya DOI milik karya lain atau judul tidak cocok. | Salin metadata yang benar dari rekaman yang ditemukan. |
| **Sitasi tidak relevan** | Topik publikasi tidak berhubungan dengan klaim. | Pastikan referensinya tidak tertukar dengan entri lain. |
| **Diduga fabrikasi** | Minimal dua indikator independen, misalnya DOI tidak ada dan judul tidak ditemukan di dua sumber. | Cari referensi itu secara manual. Bila memang tidak ada, hapus dan cari sumber yang sah. |
| **Tidak terverifikasi** | Sumber yang dipilih tidak dapat memastikan keberadaan atau isinya. | Tambah sumber lain, periksa ejaan judul atau DOI, atau cek manual. Ini bukan tuduhan. |
| **Bukti tidak cukup** | Publikasinya ada, tetapi abstraknya tidak cukup untuk menilai klaim. | Baca teks lengkapnya sendiri. Ini bukan tuduhan. |

Selain delapan status itu, **Gagal diproses** berarti ada galat teknis, misalnya sumber tidak dapat dihubungi. Jalankan ulang verifikasi untuk item tersebut.

## Kesalahan metadata ringan

Tahun yang meleset satu, atau nama penulis yang berbeda ejaan, tidak otomatis membuat status menjadi *Metadata tidak valid*. Kesalahan seperti itu tetap tercatat sebagai temuan di panel bukti, dan status mengikuti hasil penilaian dukungan.

## Mengapa ada status yang "bukan tuduhan"?

Sumber akademik tidak mencakup semua publikasi, dan abstrak tidak memuat semua isi makalah. Bila bukti tidak cukup, CiteNalar memilih abstain daripada menebak. Ketiadaan data tidak pernah dianggap bukti fabrikasi.

## Ambang sementara

Ambang keputusan saat ini belum dikalibrasi pada dataset berlabel. Panel bukti menandai keputusan semacam ini sebagai *sementara*.
