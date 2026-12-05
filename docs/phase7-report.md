# CiteNalar — Laporan Phase 7 (Build & Packaging)

> Tanggal: 2026-12-05 · Commit: `9596b79` (packaging), `c8f325d`, `78bfdb8`, `532dc59` (perbaikan) · Run final: package-windows [#47534519882](https://github.com/saminarizal/citenalar/actions/runs/47534519882), package-macos [#47534522806](https://github.com/saminarizal/citenalar/actions/runs/47534522806)
> Status: **Installer Windows x64 dan DMG macOS arm64 terbangun dan lulus uji instal/jalan di runner CI.** Keduanya **belum ditandatangani** (D3/D4) dan **belum diuji di perangkat nyata**, jadi belum boleh disebut "didukung".

## 1. Completed Tasks
| Item | Hasil |
|---|---|
| Runtime AI Engine terbundel (ADR-0004): CPython 3.12.13 standalone (via `uv python install`, checksum diverifikasi uv) + dependensi inti dari `uv.lock` (`--require-hashes`) + kode `app/` (tanpa `lab`/`spike`). Tcl/Tk/pip/test stdlib dibuang. | ✅ |
| ML pack terpisah (`engine-ml/site-packages`): extra `ml` dikurangi core, tanpa FAISS (ADR-0011). Engine memuatnya dengan `--ml-site`. | ✅ |
| `engine-manifest.json`: cara menjalankan, daftar paket + lisensi, ukuran, commit git; `files.sha256` per berkas | ✅ |
| Engine dijalankan dengan `-E -s -B`: abaikan variabel `PYTHON*` dan site pengguna; tidak menulis `.pyc` saat berjalan | ✅ |
| Desktop: `BundledEngineLocator` membaca manifest dari folder aplikasi (Windows) atau `Contents/Resources` (Mac Catalyst). Path di luar folder engine ditolak. Variabel lingkungan dev tetap diutamakan. | ✅ |
| Installer Windows (Inno Setup): per-pengguna tanpa admin, komponen ML opsional, cek WebView2, data pengguna tidak dihapus saat uninstall | ✅ |
| DMG macOS: engine + ML pack di dalam `.app`, semua Mach-O ditandatangani ad-hoc, `codesign --verify --strict` lulus | ✅ |
| Workflow `package-windows` dan `package-macos` (manual) dengan uji otomatis (§2) | ✅ |
| Panduan memasang build pengembangan: docs/26 | ✅ |

## 2. Test Results (bukti CI, run final)
| Pemeriksaan | Windows x64 (windows-latest) | macOS arm64 (xcode-27) |
|---|---|---|
| Smoke engine core: handshake, health, shutdown | ✅ handshake 1,2 s | ✅ 0,6 s |
| Smoke engine + ML pack (`ml_available=true`) | ✅ | ✅ |
| Tes .NET → runtime terbundel (`BundledEngineTests`, 8 tes termasuk engine nyata) | ✅ | ✅ |
| Instal diam → smoke dari folder instalasi | ✅ | — (DMG di-mount dan diperiksa isinya) |
| **Aplikasi dijalankan → engine terbundel menjadi proses anaknya** dengan `--ml-site` | ✅ (aplikasi hidup 40 s, 1 proses engine) | ✅ (aplikasi hidup 40 s, engine dari `Contents/Resources/engine`) |
| Uninstall diam, folder engine terhapus | ✅ | — |
| Tanda tangan bundle (ad-hoc) valid, juga setelah DMG di-mount | — | ✅ |
| CI reguler (engine 3 OS, .NET core 3 OS, build MAUI) | ✅ | ✅ |

**Ukuran.** MiB = 1024² byte. Angka "terurai" adalah ukuran berkas setelah dipasang.

| | Windows x64 | macOS arm64 |
|---|---|---|
| Installer / DMG | **352 MiB** (`CiteNalar-win-x64.exe`) | **647 MiB** (`CiteNalar-macos-arm64.dmg`) |
| Core pack terurai | 87,3 MiB (3.349 berkas) | 105,6 MiB (3.218 berkas) |
| ML pack terurai | 1.009 MiB (35.068 berkas) | 1.033 MiB (35.546 berkas) |
| Model (diunduh terpisah di menu Model AI) | belum termasuk | belum termasuk |

SHA-256 artifact final:
- `CiteNalar-win-x64.exe`: `1082785741c866abc29251c7f78ddcfd6b26399c6e57f28104a745b918f47a29`
- `CiteNalar-macos-arm64.dmg`: `91e8704f8b2491dff3793abed002ee7248325dccaeb40e35cf44cbfa03aacc0b`

## 3. Temuan dan perbaikan selama fase ini
- Windows memperlakukan `lib` dan `Lib` sebagai folder yang sama. Pembersihan Tcl/Tk awalnya ikut menghapus `threading.py` dari stdlib. Sekarang pembersihan hanya berlaku di folder biner/data Tcl.
- Manifest yang diawali BOM UTF-8 gagal dibaca `JsonDocument` (terlihat di tes macOS). Locator kini menoleransinya.
- `-p:RuntimeIdentifier` global memicu restore terkunci pada library dan gagal (NU1004). Build Mac Catalyst kini memakai RID bawaan.
- ML pack hampir seluruhnya PyTorch (±1 GB terurai). Ini alasan terkuat untuk mengevaluasi ONNX Runtime dan unduhan ML pack terpisah.

## 4. Known Issues / Belum Dikerjakan
| ID | Masalah | Rencana |
|---|---|---|
| K32 | Belum ditandatangani: SmartScreen (Windows) dan Gatekeeper (macOS) memperingatkan/memblokir | D3 (Windows signing) dan D4 (Apple Developer ID + notarisasi). Butuh keputusan dan biaya dari Anda. |
| K33 | Belum diuji di T470 dan Mac nyata | Anda, ikuti docs/26 |
| K34 | ML pack masih di dalam installer (deviasi ADR-0004). Installer lengkap besar, terutama DMG. | Unduhan ML pack terpisah setelah ada hosting rilis yang disetujui (Phase 9). Varian tanpa ML dapat dibangun dengan input `with_ml=false` (belum dijalankan). |
| K35 | Peringatan Mac Catalyst di log: `performFetchWithCompletionHandler` tanpa `UIBackgroundModes` | Tidak berdampak. Rapikan Info.plist. |
| K36 | Belum ada SBOM CycloneDX dan `SHA256SUMS.txt.sig` (docs/19 §3). Manifest sudah memuat daftar paket + lisensi. | Phase 9 |
| K37 | Varian CUDA untuk Windows tidak dibuat (PyPI torch Windows = CPU) | Ditunda; T470 tanpa GPU NVIDIA |
| K14–K31 | Dari fase sebelumnya | Tetap |

## 5. Decisions Made
- **Installer Windows per-pengguna** (`%LOCALAPPDATA%\Programs`, tanpa admin), unpackaged, self-contained (.NET + Windows App SDK).
- **ML pack sementara dibundel** sebagai komponen opsional (Windows) atau di dalam `.app` (macOS), sampai ada hosting rilis yang disetujui.
- **FAISS tidak ikut ML pack.** Produk memakai ExactVectorIndex (ADR-0011). FAISS tetap di extra `ml` hanya untuk spike.
- **Packaging hanya manual** (workflow_dispatch), karena butuh ±20–25 menit dan unduhan ±1 GB per run. Build MAUI biasa tetap berjalan otomatis per push.

## 6. Yang Dibutuhkan dari Anda
1. **Uji di T470:** unduh artifact dari run package-windows terakhir, lalu ikuti docs/26 dan kirim catatannya (waktu mulai, RAM, galat). Ini juga menggantikan spike T470 yang masih tertunda.
2. **Uji di Mac Apple Silicon** bila ada (docs/26).
3. **D3/D4:** apakah akan membeli Apple Developer Program (99 USD/tahun) dan memilih opsi signing Windows (unsigned + panduan / SignPath OSS / sertifikat komersial)?
4. Dari Phase 6a: artifact `lab-meta-runs` untuk dibekukan, kebijakan metadata produk, dan pilot anotasi.

## 7. Next Phase
**Phase 8 — Website (Astro):** semua route, download center yang **hanya** menampilkan aset yang benar-benar ada di GitHub Releases (tanpa link fiktif), SHA-256, Lighthouse/a11y. Rilis publik tetap menunggu persetujuan Anda (Phase 9).
