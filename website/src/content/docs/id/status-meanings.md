---
title: Arti status
description: Arti setiap status hasil verifikasi dan rekomendasi dalam bahasa sehari-hari, cara CiteNalar memutuskannya, dan apa yang sebaiknya Anda lakukan.
order: 4
---

Setiap sitasi diperiksa dua kali:

1. **Apakah publikasinya benar-benar ada dan ditulis dengan benar?** Ini pengecekan metadata: judul, penulis, tahun, venue, dan DOI dicocokkan dengan sumber akademik.
2. **Apakah isinya mendukung kalimat yang mengutipnya?** Kalimat di naskah dibandingkan dengan abstrak publikasi memakai model AI yang berjalan di komputer Anda.

Status menggabungkan kedua jawaban itu. Penjelasan yang sama juga ada di aplikasi: buka panel detail sebuah sitasi lalu lihat kotak **Apa artinya?**, atau tekan **Arti status** di atas daftar.

## Aman dipakai

| Status | Artinya | Yang sebaiknya Anda lakukan |
|---|---|---|
| **Didukung** | Sumber menyatakan hal yang Anda klaim. Publikasinya ada, data referensinya cocok, dan ada kalimat di sumber yang menyatakan klaim Anda. | Tidak perlu tindakan. Untuk klaim yang penting, tetap baca kalimat buktinya. |

## Perlu diperbaiki

| Status | Artinya | Yang sebaiknya Anda lakukan |
|---|---|---|
| **Tidak didukung** | Sumber membahas topik yang sama, tetapi tidak menyatakan klaim Anda. Biasanya klaim lebih kuat, lebih umum, atau lebih spesifik daripada temuan sumbernya. | Bandingkan rumusan klaim dengan kalimat bukti. Sesuaikan klaim, atau cari sumber lain di Rekomendasi sitasi. |
| **Bertentangan** | Sumber menyatakan kebalikan dari klaim Anda. Mengutipnya sebagai pendukung akan menyesatkan pembaca. | Baca sumbernya. Perbaiki klaim, atau tulis bahwa ada temuan yang berbeda ("Namun, X melaporkan sebaliknya"). |
| **Metadata tidak valid** | Publikasinya ada, tetapi data referensi yang Anda tulis salah berat, misalnya DOI milik karya lain atau judul yang jauh berbeda. | Salin data yang benar dari tabel Pengecekan metadata, lalu perbaiki entri di daftar pustaka. |
| **Sitasi tidak relevan** | Publikasinya ada dan ditulis benar, tetapi topiknya tidak berhubungan dengan klaim. Penyebab yang sering: nomor referensi tertukar atau bergeser saat revisi, atau sumber dikutip terlalu umum. | Cek apakah nomor referensinya tertukar. Ganti dengan sumber yang membahas klaim ini. |
| **Diduga fabrikasi** | Referensi ini kemungkinan tidak ada: minimal dua tanda yang saling lepas, misalnya DOI tidak terdaftar dan judulnya tidak ditemukan di dua sumber. Ini masih dugaan, bukan putusan. | Cari judulnya secara manual di Google Scholar atau situs penerbit. Bila memang tidak ada, hapus dan ganti dengan sumber yang sah. |

## Perlu dicek manual (bukan tuduhan)

| Status | Artinya | Yang sebaiknya Anda lakukan |
|---|---|---|
| **Tidak terverifikasi** | Keberadaannya tidak bisa dipastikan oleh sumber yang dipilih. Ini sering terjadi pada buku, laporan, situs web, prosiding, atau jurnal yang tidak terindeks. | Periksa ejaan judul dan DOI. Tambah sumber pencarian lalu jalankan lagi, atau cek secara manual. |
| **Bukti tidak cukup** | Publikasinya ada, tetapi abstraknya tidak cukup untuk menilai. Abstrak tidak menyatakan klaim Anda tetapi juga tidak membantahnya; dukungannya bisa saja ada di teks lengkap. | Baca teks lengkap sumbernya, terutama bagian hasil dan pembahasan. Bila tidak menemukan dukungan, cari sumber lain. |
| **Belum dinilai** | Keberadaan publikasi sudah dicek, tetapi kesesuaian isinya belum, karena model AI belum terpasang, metode yang dipakai hanya metadata (M1), atau sumber tidak menyediakan abstrak. | Unduh model di menu Model AI, lalu jalankan verifikasi dengan metode M7. |
| **Gagal diproses** | Terjadi galat teknis, misalnya sumber akademik tidak bisa dihubungi. Status ini tidak mengatakan apa pun tentang referensinya. | Jalankan verifikasi lagi. Bila berulang, periksa koneksi internet dan status sumber di menu API akademik. |

**Ditarik (retracted)** bisa muncul di samping status apa pun: penerbit menarik karya itu. Jangan dikutip sebagai pendukung; bila tetap disebut, nyatakan bahwa karya itu telah ditarik.

## Cara CiteNalar memutuskan

| Status | Aturan |
|---|---|
| Didukung | Skor dukungan (NLI) minimal 0,50 dan lebih tinggi daripada skor bertentangan. |
| Bertentangan | Skor bertentangan (NLI) minimal 0,50 dan lebih tinggi daripada skor dukungan. |
| Sitasi tidak relevan | Kemiripan topik antara klaim dan judul+abstrak di bawah 0,25, dan tidak ada potongan teks yang cukup mirip. |
| Bukti tidak cukup | Skor dukungan dari abstrak di bawah 0,50 tanpa tanda bertentangan, atau tidak ada teks yang bisa dibaca. |
| Tidak didukung | Seperti di atas, tetapi pada teks yang memadai (bukan hanya abstrak). |
| Metadata tidak valid | Kesalahan berat pada DOI atau judul. |
| Diduga fabrikasi | Minimal dua indikator fabrikasi yang independen. |

Contoh: sebuah kalimat tentang perawatan menara telekomunikasi mengutip tinjauan tentang GIS di bidang pertanian. Publikasinya ditemukan dan semua metadatanya cocok, tetapi kemiripan topiknya hanya 0,16, di bawah batas 0,25. Statusnya **Sitasi tidak relevan**: referensinya asli, tetapi diletakkan di kalimat yang salah.

### Kesalahan metadata ringan

Tahun yang meleset satu, atau nama penulis yang berbeda ejaan, tidak otomatis membuat status menjadi *Metadata tidak valid*. Kesalahan seperti itu tetap tercatat sebagai temuan di panel bukti, dan status mengikuti hasil penilaian dukungan.

### Mengapa ada status yang "bukan tuduhan"?

Sumber akademik tidak mencakup semua publikasi, dan abstrak tidak memuat semua isi makalah. Bila bukti tidak cukup, CiteNalar memilih abstain daripada menebak. Ketiadaan data tidak pernah dianggap bukti fabrikasi.

### Ambang sementara

Ambang keputusan saat ini belum dikalibrasi pada dataset berlabel. Panel bukti menandai keputusan semacam ini sebagai *sementara*. Untuk skor yang dekat dengan ambang, cek manual.

## Status di Rekomendasi sitasi

Di Rekomendasi sitasi, status menjawab satu pertanyaan: **apakah kandidat ini bisa dipakai untuk menopang klaim Anda?** Kandidat berasal dari pencarian sumber akademik, jadi keberadaannya tidak perlu dicek lagi.

| Status | Artinya untuk kandidat |
|---|---|
| **Didukung** | Bisa dipakai sebagai sitasi pendukung. Baca kalimat buktinya dulu, lalu cek sumber aslinya. |
| **Bukti tidak cukup** | Abstraknya tidak cukup untuk menilai. Baca teks lengkapnya sebelum dipakai. |
| **Tidak didukung** | Membahas topik yang sama tetapi tidak menyatakan klaim Anda. Jangan dipakai sebagai penopang klaim. |
| **Bertentangan** | Menyatakan kebalikan klaim Anda. Bisa berguna sebagai kontra-argumen, bukan sebagai penopang. |
| **Sitasi tidak relevan** | Topiknya berbeda dari klaim Anda. Abaikan kandidat ini. |
| **Belum dinilai** | Isinya belum dinilai karena model AI belum terpasang atau sumber tidak menyediakan abstrak. |
