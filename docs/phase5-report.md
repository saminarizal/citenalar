# CiteNalar — Laporan Phase 5 (Desktop App)

> Tanggal: 2026-12-05 · Commit: `3c0eba4` (5a engine), `efa01d0` (5b desktop) · Repo: https://github.com/saminarizal/citenalar
> Status: **Alur verifikasi end-to-end tersedia di Desktop dan hijau di CI 3 OS** (build + tes, termasuk tes integrasi .NET↔engine). Aplikasi **belum diuji interaktif** di T470 maupun Mac. Dukungan platform belum boleh diklaim sebelum uji itu.

## 1. Completed Tasks
| Sub-tahap | Item | Hasil |
|---|---|---|
| 5a | Engine: job `POST /v1/verify`. Klaim final dikirim Desktop; metadata diverifikasi sekali per referensi, lalu dukungan per klaim. Progres per fase, error per item, batal mempertahankan hasil yang sudah selesai | ✅ |
| 5a | Model yang dibutuhkan metode diperiksa **sebelum** job dimulai (409 `MODEL_NOT_INSTALLED`, bukan gagal di tengah) | ✅ |
| 5a | Laporan HTML mandiri (siap cetak PDF), CSV (aman dari formula injection), JSON; `DELETE /v1/models/{id}` | ✅ |
| 5b | Workspace: buat/aktifkan/ubah nama/arsipkan proyek. Proyek terakhir dipilih otomatis saat aplikasi dibuka | ✅ |
| 5b | Dokumen: impor PDF/DOCX/TXT/MD (≤ 50 MB) ke `<data engine>/documents/<sha256>.<ext>`; dedup per proyek. Berkas dihapus dari disk hanya bila tidak dipakai proyek lain | ✅ |
| 5b | Verifikasi 5 langkah: pilih dokumen → ekstraksi → **tinjau pemetaan** → konfigurasi → jalankan → hasil | ✅ |
| 5b | Tinjau pemetaan: sitasi ambigu/tidak cocok tidak ikut sampai referensinya dipilih pengguna. DOI, judul, dan tahun hasil parsing bisa dikoreksi | ✅ |
| 5b | Konfigurasi: M7 hanya aktif bila model terpasang (jika tidak, M1). Pilihan sumber metadata. Pemberitahuan data apa yang dikirim (hanya DOI/judul/penulis/tahun) | ✅ |
| 5b | Hasil: chip status 8 kategori + `error`, filter status, panel bukti 13 bagian, ekspor HTML/CSV/JSON ke `<data>/exports/` | ✅ |
| 5b | Riwayat verifikasi: hasil dibaca dari app.db, sehingga bukti bisa ditinjau ulang **tanpa engine dan tanpa jaringan** | ✅ |
| 5b | Model AI: revisi dipin, unduh (polling), cek integritas sha256, hapus | ✅ |
| 5b | Dashboard dengan angka nyata dari app.db + empty state; navigasi berkelompok; indikator proyek aktif di header | ✅ |
| 5b | app.db migrasi v3 (`documents`, `verification_jobs`, `verification_results`) | ✅ |

## 2. Test Results (bukti CI, commit `efa01d0`)
| Suite | Ubuntu | Windows | macOS arm64 |
|---|---|---|---|
| Engine pytest — 185 test (ruff + mypy strict bersih) | ✅ | ✅ | ✅ |
| .NET core (Domain/Application/Infrastructure + tes) | ✅ | ✅ | ✅ |
| Build MAUI Desktop | — | ✅ (`build-windows`) | ✅ (`build-macos`) |

Tes .NET baru:
- **Workspace (7 tes):**
  - Impor, dedup, dan hapus yang aman lintas proyek.
  - Format tidak didukung atau berkas kosong ditolak.
  - Penyimpanan menolak path traversal.
  - Pemilihan proyek aktif otomatis.
  - Roundtrip job dan hasil verifikasi di app.db beserta hitungan dashboard.
  - Pemetaan baris: multi-referensi dipecah; sitasi ambigu tidak terpilih.
  - Pembangunan klaim memakai koreksi pengguna dan ID unik.
- **Integrasi .NET↔engine (offline):**
  - Parse lewat path di data dir; path di luar data dir ditolak.
  - M7 tanpa model → 409 sebelum job dimulai.
  - Job M1 dengan sumber yang tidak dicari otomatis → semua `unverified` dengan aturan `R1:no_provider_coverage`. Ini abstensi, bukan tuduhan fabrikasi.
  - Laporan HTML/CSV dan daftar model dengan revisi dipin.

Kontrak ini juga dicocokkan langsung terhadap engine Python di workspace pengembangan sebelum push.

## 3. Temuan
- Klaim dengan beberapa referensi (mis. `[1], [2]`) dipecah menjadi pasangan klaim×referensi dengan ID `cid:rid`. Tanpa itu, satu referensi yang tidak mendukung bisa tertutup referensi lain.
- Status `error` disimpan terpisah dari 8 status keputusan. Dengan begitu, kegagalan teknis (mis. sumber timeout) tidak terbaca sebagai hasil verifikasi.

## 4. Files Created / Modified (ringkas)
- **Engine:** `pipeline/jobs.py`, `reporting/`, `api/v1/verification.py`, `application.py`, `tests/test_verify_jobs.py`.
- **.NET:**
  - `Shared/Engine/VerificationDtos.cs`
  - `Domain/Documents/ProjectDocument.cs`
  - `Application/{Workspace,Verification}/`
  - `Infrastructure/{Engine/EngineVerificationClient,Persistence/FileDocumentStorage,Persistence/SqliteWorkspaceStore}.cs`
  - `AppDatabase` v3, `AppDbContext`
- **Halaman:** `Projects`, `Documents`, `Verify`, `VerificationHistory`, `Settings/Models`.
- **Komponen:** `Shared/StatusChip`, `Shared/EvidencePanel`.
- **Lainnya:** `Home`, `MainLayout`, `MauiProgram`, `AppPaths.ExportsDirectory`, `app.css`.
- **Tes:** `WorkspaceTests.cs`, `VerificationIntegrationTests.cs`.
- **Docs:** 07 (deviasi Phase 5), 08, 23, CHANGELOG.

## 5. Known Issues / Belum Dikerjakan
| ID | Masalah | Rencana |
|---|---|---|
| K21 | Belum diuji interaktif di Windows (T470) dan macOS — CI hanya membuktikan build dan tes | Anda (lihat §7) |
| K22 | UI hanya berbahasa Indonesia; `.resx` ID/EN belum (penjelasan dan laporan sudah ID/EN) | Phase 5 lanjutan / sebelum rilis |
| K23 | Audit aksesibilitas belum (sudah ada label ARIA, ikon + teks pada status, fokus judul) | Sebelum rilis |
| K24 | Hasil ekstraksi tidak dipersist: membuka ulang dokumen = parse ulang. Koreksi referensi tidak tersimpan untuk job berikutnya | Bila dibutuhkan pengguna |
| K25 | Settings umum (folder data, backup/restore `.cnbackup`, integrity check) belum | Phase 7 |
| K26 | Evidence Explorer lintas job (cari bukti di semua hasil) belum; panel bukti per sitasi sudah ada | Setelah uji pengguna |
| K27 | Job engine hilang bila engine dimatikan saat berjalan. Riwayat menyimpan job yang selesai saja; job terputus tetap berstatus `running` | Tandai `interrupted` saat start |
| K14–K20 | Dari Phase 4: full-text OA, I4/I5, kalibrasi, M4/M5, model Inggris, akurasi ekstraksi belum diukur, ambang provisional | Tetap |

## 6. Decisions Made
- **Pemetaan ditinjau sebelum verifikasi** (bukan otomatis penuh). Sitasi ambigu tidak pernah dipetakan diam-diam.
- **Hasil disimpan sebagai `result_json` utuh** + kolom ringkasan (deviasi dari desain 07 §3; alasan di 07 §5). Ini menjaga reproduksibilitas tampilan bukti tanpa engine.
- **Berkas dokumen dinamai sha256** di folder data engine. Engine hanya menerima path di folder itu.
- **Polling, bukan SSE**, untuk semua job (pencarian, verifikasi, unduh model). Desain `install` + SSE di 08 diganti.

## 7. Yang Dibutuhkan dari Anda
1. **Uji interaktif di T470:** `scripts\spike-windows.ps1 -LaunchApp`. Lalu coba alur berikut dan laporkan apa pun yang macet atau membingungkan:
   - Buat proyek → impor satu PDF tesis/paper Anda → Verifikasi (M1).
   - Unduh model di Model AI → ulangi dengan M7.
2. Konfirmasi **D13** (ExactVectorIndex) dan pilot anotasi **DS-SUPPORT (D8)** — masih tertunda.

## 8. Next Phase
**Phase 6 — Research:** SLR + PRISMA 2020, guideline anotasi + pilot κ, dataset v1.0, baseline M1–M7, ablasi, evaluasi provider, analisis galat. Hasil `lab-scifact` (DS-EXT, support-only) menjadi pembanding eksternal pertama.
