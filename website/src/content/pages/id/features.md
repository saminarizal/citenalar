---
title: Fitur
description: Apa yang sudah bisa dilakukan CiteNalar hari ini, dan apa yang masih dikerjakan.
---

## Pencarian literatur

- Satu kueri dikirim ke beberapa sumber sekaligus: Crossref, OpenAlex, Semantic Scholar, PubMed, dan Scopus (dengan API key Elsevier).
- Sintaks boolean: `AND`, `OR`, `NOT`, kurung, `"frasa eksak"`, `-kata` untuk mengecualikan, serta `title:` dan `author:`. Bila sebuah sumber tidak mendukung operator tertentu, CiteNalar menampilkan peringatannya. Tidak ada bagian kueri yang dibuang diam-diam.
- Filter tahun, penulis, jurnal, ISSN, PMID, dan pencarian langsung lewat DOI.
- Hasil dari berbagai sumber digabung tanpa duplikat. Urutan pencocokan: DOI, ID penyedia, lalu judul + tahun + penulis pertama. Dua DOI berbeda tidak pernah digabung.
- Peringkat relevansi gabungan memakai *reciprocal rank fusion*.
- Jumlah sitasi ditampilkan per sumber, bersama tanggal pengambilannya. Angka dari sumber berbeda tidak dijumlahkan.
- Indeks h, g, dan i10 dihitung dari satu sumber yang Anda pilih.
- Riwayat pencarian tersimpan di komputer Anda. Hasil disimpan sementara selama 7 hari agar pencarian ulang tidak menghabiskan kuota.

## Verifikasi sitasi

- Impor naskah PDF, DOCX, TXT, atau Markdown ke dalam proyek.
- Sitasi numerik ([1], [2–4]) dan author-year (Santos, 2019) dikenali. Daftar pustaka gaya APA, IEEE, dan Vancouver diurai.
- Anda meninjau pemetaan sitasi ke daftar pustaka sebelum verifikasi. Sitasi yang ambigu tidak dipetakan otomatis.
- Pemeriksaan metadata: apakah publikasinya ada, dan apakah DOI, judul, penulis, tahun, serta venue cocok.
- Status *Diduga fabrikasi* hanya diberikan bila ada minimal dua indikator independen.
- Penilaian dukungan klaim memakai retrieval hibrida (BM25 + embedding) dan model NLI terhadap abstrak referensi.
- Setiap hasil punya panel bukti: kalimat yang dipakai, sumbernya, skor, aturan keputusan yang berlaku, dan penjelasan.
- Laporan dapat diekspor sebagai HTML (siap cetak ke PDF), CSV, atau JSON.
- Riwayat verifikasi dapat dibuka kembali tanpa koneksi internet.

## Privasi dan kendali

- Semua pemrosesan dokumen dan model AI berjalan di komputer Anda.
- Anda memilih sumber mana yang dihubungi. Untuk verifikasi, hanya DOI, judul, penulis, dan tahun referensi yang dikirim.
- Model AI diunduh hanya saat Anda memintanya, pada versi yang dikunci, lalu diperiksa integritasnya.

## Masih dikerjakan

- Pengambilan teks lengkap open access (PubMed Central, tautan OA resmi) sebagai bukti tambahan.
- Layar impor berkas BibTeX, RIS, CSV, dan JSON. Dukungannya sudah ada di AI Engine.
- Panel transparansi untuk melihat setiap permintaan ke sumber akademik.
- Antarmuka dwibahasa penuh. Saat ini antarmuka aplikasi berbahasa Indonesia; penjelasan dan laporan sudah tersedia dalam Indonesia dan Inggris.
- Kalibrasi skor keyakinan, dan model yang andal untuk klaim berbahasa Indonesia.
