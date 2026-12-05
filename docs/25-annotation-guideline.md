# 25 — Guideline Anotasi DS-SUPPORT (v0.1, untuk pilot)

> Status: **draf pilot**, akan direvisi setelah pilot 50 item (docs/15 §5). Contoh di dokumen ini **sintetis**: klaim, judul, dan abstraknya karangan sendiri, bukan kutipan publikasi.

## 1. Tujuan dan lingkup
Setiap item berisi **satu klaim** dari sebuah artikel, **konteks** di sekitarnya, **referensi yang dikutip**, dan **abstrak referensi itu**. Tugas Anda adalah menilai: *apakah abstrak referensi mendukung klaim yang dikutip?*

- **Lingkup pilot: abstrak saja.** Jangan membuka full text, Google Scholar, atau sumber lain. Kalau abstrak tidak cukup untuk memutuskan, itu sendiri adalah jawaban (`insufficient_evidence`).
- Nilai klaim sebagaimana ditulis penulis yang mengutip, **bukan** kebenaran ilmiahnya secara umum.
- Anotasi dilakukan **mandiri**. Jangan berdiskusi dengan anotator lain dan jangan melihat keluaran CiteNalar.

## 2. Label

| Label | Kapan dipakai | Status produk |
|---|---|---|
| `supported` | Abstrak menyatakan isi klaim, secara eksplisit atau dengan parafrase yang setara. Untuk klaim latar belakang yang umum (mis. "X telah diteliti [1]"), cukup bila abstrak memang membahas X. | SUPPORTED |
| `contradictory` | Abstrak menyatakan **kebalikan** klaim: arah efek berlawanan, angka berbeda secara bermakna, atau kesimpulan yang menolak klaim. | CONTRADICTORY |
| `unsupported` | Topiknya relevan dan abstrak **membahas titik yang diklaim**, tetapi isinya tidak cocok: klaim melebih-lebihkan (*overclaim*), menggeneralisasi ke populasi/kondisi lain, atau mengubah hedging ("may" → "does"). | UNSUPPORTED |
| `insufficient_evidence` | Topiknya relevan, tetapi abstrak **tidak menyebut** titik yang diklaim sama sekali, sehingga mungkin saja dibahas di full text. | INSUFFICIENT_EVIDENCE |
| `irrelevant` | Abstrak membahas topik yang tidak berhubungan dengan klaim. | IRRELEVANT_CITATION |
| `skip` | Item tidak layak dinilai: kalimatnya bukan klaim (judul, potongan tabel), ekstraksinya rusak, atau abstraknya jelas milik karya lain. Item `skip` dikeluarkan dari dataset. | — |

**Pembeda terpenting:**
- `unsupported` vs `insufficient_evidence`: apakah abstrak **berbicara tentang titik yang sama**? Kalau ya tetapi tidak cocok → `unsupported`. Kalau abstrak diam saja → `insufficient_evidence`.
- `unsupported` vs `contradictory`: `contradictory` hanya bila abstrak menyatakan hal yang berlawanan. Ketidakcocokan cakupan atau kekuatan klaim → `unsupported`.

## 3. Urutan keputusan
1. Apakah item layak dinilai? Jika tidak → `skip`.
2. Apakah abstrak relevan dengan topik klaim? Jika tidak → `irrelevant`.
3. Apakah abstrak menyatakan kebalikan klaim? Jika ya → `contradictory`.
4. Apakah abstrak menyatakan isi klaim? Jika ya → `supported`.
5. Apakah abstrak membahas titik yang diklaim, tetapi tidak cocok? Jika ya → `unsupported`.
6. Selain itu → `insufficient_evidence`.

## 4. Kasus sulit
- **Klaim majemuk** ("A meningkatkan B dan menurunkan C [1]"): label `supported` hanya bila **semua** bagian yang dikutip didukung. Bila satu bagian didukung dan bagian lain tidak disebut → `insufficient_evidence`. Bila ada bagian yang dibahas tetapi tidak cocok → `unsupported`. Tulis catatan di kolom `note`.
- **Angka dan satuan**: selisih pembulatan wajar (12,4% vs "sekitar 12%") tetap `supported`. Angka yang berbeda bermakna (12% vs 30%) atau satuan yang keliru → `contradictory` bila arah/besarannya berlawanan, selain itu `unsupported`.
- **Hedging**: abstrak "mungkin berhubungan" dikutip sebagai "terbukti menyebabkan" → `unsupported`.
- **Sitasi metode, dataset, atau alat** ("kami memakai metode X [1]"): `supported` bila abstrak memperkenalkan atau menjelaskan X.
- **Beberapa sitasi pada satu kalimat**: setiap pasangan klaim–referensi dinilai sendiri. Jangan menganggap referensi lain ikut mendukung.
- **Kutipan sekunder** (referensi hanya mengutip pihak lain): nilai berdasarkan apa yang dinyatakan abstrak itu sendiri.

## 5. Kolom yang diisi
- `label` — wajib, salah satu dari tabel §2.
- `confidence` — 1 (ragu), 2 (cukup yakin), 3 (yakin).
- `note` — wajib bila `confidence` = 1, bila label `contradictory`, atau untuk klaim majemuk. Tulis singkat alasannya.

Jangan mengubah kolom lain, jangan menambah/menghapus baris, dan jangan mengurutkan ulang. Simpan dalam format CSV (UTF-8).

## 6. Contoh (sintetis)

| Klaim | Abstrak (ringkas) | Label | Alasan |
|---|---|---|---|
| "Irigasi tetes menurunkan pemakaian air sekitar 30% pada lahan jagung [1]." | "...irigasi tetes mengurangi konsumsi air 28–33% dibanding irigasi alur pada jagung..." | `supported` | Angka dalam rentang, tanaman sama. |
| "Irigasi tetes menurunkan hasil panen jagung [1]." | "...hasil panen tidak berbeda nyata antara kedua metode..." | `unsupported` | Abstrak membahas hasil panen, tetapi tidak ada penurunan. Ini bukan kebalikan langsung. |
| "Irigasi tetes meningkatkan salinitas tanah [1]." | "...salinitas tanah lebih rendah pada petak irigasi tetes..." | `contradictory` | Arah efek berlawanan. |
| "Irigasi tetes mengurangi kebutuhan tenaga kerja [1]." | "...efisiensi air dan hasil panen jagung..." (tidak menyebut tenaga kerja) | `insufficient_evidence` | Topik relevan, titik yang diklaim tidak dibahas. |
| "Irigasi tetes meningkatkan efisiensi air [1]." | "...pengaruh pupuk organik terhadap mikroba tanah..." | `irrelevant` | Topik berbeda. |

## 7. Pilot dan kesepakatan
1. Sampel **50 item** acak. Sampel yang sama diberikan ke setiap anotator, dengan urutan acak yang berbeda per anotator.
2. Hitung **κ Cohen** per pasangan anotator (dengan CI95 bootstrap) dan **α Krippendorff** (nominal). Item `skip` dikeluarkan dari perhitungan.
3. Targetnya κ ≥ 0,6. Nilainya **dilaporkan apa adanya**; nilai di bawah target berarti guideline direvisi, bukan angkanya disesuaikan.
4. Tinjau matriks kebingungan dan daftar ketidaksepakatan, lalu revisi guideline (v0.2) sebelum anotasi penuh.
5. Ketidaksepakatan diadjudikasi oleh anotator ketiga atau pembimbing. Label akhir dan keterangan *agreed/adjudicated* disimpan per item.

## 8. Perintah (Lab)
```bash
# 1. Kandidat dari artikel OA (catat lisensinya); butuh koneksi ke penyedia metadata
uv run python -m app.lab candidates artikel1.pdf artikel2.pdf --license "CC BY 4.0" --out cands.jsonl
# 2. CSV buta per anotator (pilot 50 item, sampel sama untuk semua)
uv run python -m app.lab annotate-export cands.jsonl --annotator A --sample 50 --out pilot/A.csv
uv run python -m app.lab annotate-export cands.jsonl --annotator B --sample 50 --out pilot/B.csv
# 3. Setelah diisi: kesepakatan + templat adjudikasi
uv run python -m app.lab agreement pilot/A.csv pilot/B.csv --adjudication-template pilot/adjudikasi.csv
# 4. Isi kolom label di adjudikasi.csv, lalu bentuk dataset (grouped split per dokumen)
uv run python -m app.lab adjudicate cands.jsonl --annotations pilot/A.csv pilot/B.csv \
  --adjudication pilot/adjudikasi.csv --out ds-support-pilot.jsonl
```

## 9. Riwayat revisi
| Versi | Tanggal | Perubahan |
|---|---|---|
| 0.1 | 2026-12-05 | Draf awal untuk pilot. |
