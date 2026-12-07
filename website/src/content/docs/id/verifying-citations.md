---
title: Memverifikasi sitasi
description: Lima langkah verifikasi di aplikasi, dan cara membaca panel bukti.
order: 3
---

Buka **Verifikasi sitasi**. Langkah pertamanya menampilkan semua naskah proyek sebagai kartu atau daftar: impor naskah baru dengan **Impor dokumen**, pilih naskah, lalu tekan **Ekstrak sitasi**. Menu ⋮ pada setiap naskah berisi **Lihat riwayat verifikasi** dan **Hapus dari proyek** (berkas asli dan riwayat verifikasinya tidak ikut terhapus). Sejak 0.1.7 menu **Dokumen** digabung ke halaman ini.

## 1. Pilih dokumen dan ekstrak

CiteNalar mengurai naskah, mengenali gaya sitasi (numerik atau author-year), lalu memecah daftar pustaka per entri. Ringkasan menampilkan jumlah sitasi yang terpetakan otomatis, yang ambigu, dan yang tidak cocok.

## 2. Tinjau ekstraksi

Langkah ini menentukan kualitas hasil, jadi jangan dilewati.

- **Pemetaan sitasi.** Untuk sitasi yang ambigu atau tidak cocok, pilih referensi yang benar dari daftar, atau biarkan kosong untuk mengecualikannya. Sitasi ambigu tidak pernah dipetakan otomatis.
- **Daftar pustaka.** Perbaiki DOI, judul, atau tahun bila hasil parsing keliru. Nilai yang Anda koreksi itulah yang diverifikasi.

Sitasi dengan beberapa referensi, misalnya `[2–4]`, dipecah menjadi satu pasangan per referensi, sehingga setiap referensi dinilai sendiri.

## 3. Konfigurasi

- **Metode.** *HCV-RAG penuh* (M7) bila komponen AI dan kedua model terpasang; selain itu *Metadata saja* (M1).
- **Sumber metadata.** Pilih sumber yang dihubungi. Lebih dari satu sumber dianjurkan: status *Diduga fabrikasi* membutuhkan minimal dua sumber yang menjawab.
- **Bahasa penjelasan.** Indonesia atau Inggris.

Layar ini juga menyebutkan data yang dikirim: hanya DOI, judul, penulis, dan tahun referensi.

## 4. Jalankan

Progres ditampilkan per fase: pemeriksaan referensi, lalu penilaian dukungan klaim. Bila Anda membatalkan di tengah jalan, hasil yang sudah selesai tetap disimpan.

## 5. Baca hasil

Setiap sitasi mendapat satu dari [delapan status](/docs/status-meanings/), atau *Gagal diproses* bila ada galat teknis, misalnya sumber tidak dapat dihubungi. Saring hasil per status, lalu buka **panel bukti** untuk melihat:

- klaim dan referensi yang dinilai,
- hasil pemeriksaan tiap field metadata dan indikator fabrikasi,
- sumber yang ditanya beserta jawabannya,
- potongan bukti, skor retrieval, dan skor NLI (implikasi, netral, kontradiksi),
- aturan keputusan yang berlaku, dan apakah ambang masih sementara,
- penjelasan dalam bahasa yang Anda pilih.

Ekspor laporan sebagai **HTML** (dapat dicetak ke PDF dari browser), **CSV**, atau **JSON**. Laporan tersimpan di folder `exports` di folder data CiteNalar.

Hasil yang sudah selesai dapat dibuka lagi kapan saja di **Riwayat verifikasi**, juga tanpa internet.

## 6. Retraksi, rekomendasi, dan naskah berkomentar

- **Ditarik**: bila publikasi yang dikutip sudah ditarik (data penerbit dan Retraction Watch via Crossref), hasilnya diberi tanda merah beserta tautan pemberitahuannya. Statusnya tidak berubah, tetapi karya itu sebaiknya tidak dikutip sebagai pendukung. Expression of concern dan koreksi juga ditandai.
- **Cari sitasi pengganti**: untuk sitasi yang perlu ditinjau, tombol ini membuka Rekomendasi sitasi dengan klaim yang sama. Pencarian dan penilaian kandidat berjalan di latar belakang: Anda boleh membuka menu lain, progresnya tampil di bilah status, dan notifikasi muncul saat selesai. Hasil hanya disimpan selama aplikasi terbuka.
- **Buat paragraf (eksperimen)**: di Rekomendasi sitasi, centang hingga 5 kandidat yang sudah dinilai, lalu tekan *Buat paragraf*. LLM lokal (Ollama di komputer Anda) menulis paragraf hanya dari kalimat bukti kandidat itu, dengan sitasi dari metadata. Setiap kalimat diberi jejak sumber; yang tidak didukung tidak masuk paragraf, dan kesimpulan gabungan yang tidak didukung satu sumber pun ditandai *Sintesis: periksa*. Butuh Ollama dan model `qwen2.5:3b`; anggap hasilnya sebagai draf.
- **Naskah berkomentar**: di Laporan riset, pilih format *Naskah + komentar* untuk mendapat salinan naskah Word dengan komentar di setiap penanda sitasi yang perlu ditinjau. Naskah asli tidak diubah; hanya untuk berkas .docx.

## Saran

- Mulai dengan M1 untuk menemukan referensi yang bermasalah, lalu jalankan M7 untuk menilai dukungan klaim.
- Anggap setiap status sebagai petunjuk untuk diperiksa, bukan vonis.
