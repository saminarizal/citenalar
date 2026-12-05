# CiteNalar — Laporan Phase 8 (Website)

> Tanggal: 2026-12-05 · Commit: `152f731` · CI: build-website [#47539171238](https://github.com/saminarizal/citenalar/actions/runs/47539171238)
> Status: **Website lengkap (41 halaman, ID + EN) dan hijau di CI, tetapi BELUM dipublikasikan.** Deploy dan domain menunggu persetujuan Anda (docs/19: tidak ada deployment publik tanpa persetujuan).

## 1. Completed Tasks
| Item | Hasil |
|---|---|
| Semua route sitemap docs/11 dalam dua bahasa: beranda, fitur, cara kerja, unduh, instalasi, kebutuhan sistem, dokumentasi (indeks + 5 halaman), sumber akademik, riset, FAQ, privasi, lisensi, tentang, kontak, changelog, 404 | ✅ |
| Beranda: contoh sitasi beranotasi (klaim → daftar pustaka → cek metadata → bukti abstrak → skor NLI → status), diberi label "data rekaan" | ✅ |
| Download center (FR-WEB-02/03): membaca GitHub Releases saat build. Draft disembunyikan, hanya aset yang benar-benar terunggah yang tampil. SHA-256 hanya dari `SHA256SUMS.txt` atau *digest* GitHub, tidak pernah dihitung atau ditebak. Ada empty state dan error state yang jujur. | ✅ |
| Changelog diambil langsung dari `CHANGELOG.md` di repo (satu sumber kebenaran) | ✅ |
| Terang/gelap, navigasi keyboard, skip link, `aria-current`, `hreflang`, tanpa cookie/analitik/skrip pihak ketiga | ✅ |
| CI: unit test data rilis, build dengan fixture (render + hash + draft tersembunyi), build dengan data GitHub asli (mode ketat), cek tautan internal, Lighthouse | ✅ |

## 2. Test Results
| Pemeriksaan | Hasil |
|---|---|
| `astro check` | 0 galat, 0 peringatan |
| Unit test `releases.mjs` (jenis aset, parsing SHA256SUMS, draft disembunyikan, sumber hash) | 3/3 lulus |
| Build dengan data GitHub Releases asli | ✅. Belum ada rilis, jadi halaman Unduh menampilkan "Belum ada rilis". |
| Cek tautan internal | 1.101 tautan di 41 halaman, 0 rusak |
| Lighthouse (desktop) pada 6 halaman sampel | Aksesibilitas, best practices, SEO: 100 di keenam halaman (lokal; CI lulus ambang ≥ 0,95/0,9/0,9) |
| Lebar halaman di layar 390 px (7 halaman) | Tanpa scroll horizontal |

Satu masalah ditemukan dan diperbaiki saat uji: kontras chip "Didukung" (putih di atas teal-600 = 3,7:1). Chip sekarang memakai teal-700, yang memenuhi WCAG AA.

## 3. Prinsip isi
Setiap klaim di situs dicocokkan dengan kondisi aplikasi saat ini:
- **Label menu** sesuai aplikasi (mis. "Test Connection", "Periksa integritas").
- **Fitur yang belum ada di aplikasi ditulis sebagai "masih dikerjakan"**, meskipun engine sudah mendukungnya: layar impor BibTeX/RIS, panel transparansi permintaan, dan teks lengkap OA. Sebuah klaim bahwa dokumen pengguna dipakai sebagai bukti juga dikoreksi, karena aplikasi baru membaca abstrak.
- **Tidak ada angka akurasi.** Halaman Riset menyatakan hasil belum dipublikasikan.
- **Kebutuhan sistem mengikuti data nyata:** macOS 14+ karena wheel PyTorch, ukuran dari build Phase 7, dan RAM ditandai sebagai target yang belum diukur.

## 4. Known Issues / Belum Dikerjakan
| ID | Masalah | Rencana |
|---|---|---|
| K38 | Situs belum di-deploy. Domain `citenalar.org` di konfigurasi baru rencana (belum dicek ketersediaan/kepemilikan). | Keputusan Anda: hosting (GitHub Pages/Cloudflare Pages) dan domain |
| K39 | Audit a11y manual (pembaca layar NVDA/VoiceOver) belum | Sebelum rilis |
| K40 | Changelog hanya berbahasa Indonesia, juga di versi EN (dinyatakan di halaman) | Bila diperlukan |
| K41 | Tautan eksternal tidak dicek otomatis (hanya tautan internal) | Pemeriksa tautan eksternal terjadwal, opsional |
| K42 | Panduan instalasi mendeskripsikan installer Phase 7 yang belum pernah dirilis publik | Diperbarui saat rilis pertama |

## 5. Decisions Made
- **Tanpa deploy otomatis.** Workflow hanya membangun dan menguji. Rebuild juga dipicu oleh event *release*, sehingga halaman Unduh bisa diperbarui setelah deploy disetujui.
- **Data rilis dibaca saat build, bukan di browser.** Pengunjung tidak menghubungi API GitHub; tidak ada skrip pihak ketiga.
- **Konten panjang ditulis sebagai Markdown per bahasa** (`src/content/{pages,docs}/{id,en}`), agar mudah disunting tanpa menyentuh kode.

## 6. Yang Dibutuhkan dari Anda
1. **Lanjutkan uji installer di T470** (sedang berjalan). Hasilnya juga memperbarui halaman Kebutuhan sistem.
2. **Putuskan hosting dan domain website.** Opsinya GitHub Pages (gratis, `saminarizal.github.io/citenalar`) atau domain sendiri. Situs baru dipublikasikan setelah Anda setuju.
3. Pratinjau situs: unduh artifact `website-dist` dari run CI di atas, ekstrak, lalu buka `index.html` lewat server lokal (mis. `npx serve`).

## 7. Next Phase
**Phase 9 — Release:** security/perf/E2E/UAT, dokumentasi, SBOM + tanda tangan checksum, persetujuan rilis publik, Definition of Done. Rilis bergantung pada hasil uji perangkat nyata (K33) dan keputusan signing (D3/D4).
