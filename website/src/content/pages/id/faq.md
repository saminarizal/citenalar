---
title: Pertanyaan umum
description: Jawaban singkat tentang cara kerja, privasi, dan batasan CiteNalar.
---

## Apakah CiteNalar bisa membuktikan sebuah referensi palsu?

Tidak. CiteNalar menunjukkan indikator, dan status *Diduga fabrikasi* hanya diberikan bila minimal dua indikator independen ditemukan. Referensi yang sangat baru, terbitan lokal, atau tidak terindeks bisa saja tidak ditemukan padahal nyata. Selalu periksa sendiri sebelum menyimpulkan.

## Apa bedanya *Tidak terverifikasi* dengan *Diduga fabrikasi*?

*Tidak terverifikasi* berarti sumber yang dipilih tidak bisa memastikan; sistem memilih abstain. Status ini bukan tuduhan. *Diduga fabrikasi* butuh bukti dari beberapa arah, misalnya DOI yang tidak ada dan judul yang tidak ditemukan di dua sumber.

## Apakah naskah saya diunggah ke internet?

Tidak. Naskah diproses di komputer Anda. Ke sumber akademik hanya dikirim kueri pencarian dan metadata referensi (DOI, judul, penulis, tahun). Lihat [Privasi](/privacy/).

## Apakah butuh API key?

Tidak wajib untuk mulai. Crossref, Semantic Scholar, dan PubMed dapat dipakai tanpa key. OpenAlex mewajibkan key gratis, dan Scopus membutuhkan key Elsevier serta langganan institusi. Lihat [konfigurasi API](/docs/api-configuration/).

## Apakah CiteNalar mencari di Google Scholar?

Tidak secara otomatis. Google Scholar tidak menyediakan API resmi dan melarang akses otomatis. CiteNalar hanya membuka pencarian Google Scholar di browser Anda.

## Apakah CiteNalar memakai ChatGPT atau LLM online?

Tidak. Penilaian dukungan memakai model NLI dan embedding yang berjalan di komputer Anda. Penjelasan disusun dari templat tetap, bukan dari model generatif.

Satu-satunya fitur generatif adalah eksperimen *parafrase berjejak*, dan itu pun opsional: ia memakai Ollama yang Anda pasang sendiri di komputer ini, bukan layanan online. Setiap kalimat hasilnya diperiksa ulang terhadap kalimat sumbernya, dan hanya kalimat yang didukung yang dipakai.

## Mengapa klaim saya *Bukti tidak cukup* padahal referensinya benar?

CiteNalar saat ini hanya membaca abstrak referensi. Bila klaim didukung oleh isi teks lengkap yang tidak ada di abstrak, sistem tidak bisa memastikannya dan memilih abstain. Pengambilan teks lengkap open access sebagai bukti tambahan sedang dikerjakan.

## Apakah bisa untuk naskah berbahasa Indonesia?

Ekstraksi sitasi dan verifikasi metadata bekerja untuk naskah berbahasa Indonesia. Penilaian dukungan klaim memakai model berbahasa Inggris, jadi hasilnya untuk klaim berbahasa Indonesia belum andal.

## Seberapa akurat CiteNalar?

Evaluasi pada dataset tesis sedang berjalan. Angka akan dipublikasikan di halaman [Riset](/research/) setelah evaluasi selesai, lengkap dengan interval kepercayaan dan batasannya.

## Berapa biayanya?

Gratis dan sumber terbuka (Apache-2.0). Beberapa sumber akademik memiliki kuota atau langganan sendiri.

## Mengapa Windows atau macOS memperingatkan saat memasang?

Installer belum ditandatangani secara digital. Cocokkan SHA-256 berkas dengan nilai di halaman [Unduh](/download/), lalu ikuti [panduan instalasi](/installation/).
