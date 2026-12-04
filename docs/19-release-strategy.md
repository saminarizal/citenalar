# 19 — Release Strategy

> Status: Draft Phase 0

## 1. Versioning
- SemVer `MAJOR.MINOR.PATCH`; pra-rilis `-alpha.N`, `-beta.N`, `-rc.N`.
- Versi terpisah tapi tercatat: app, engine API (`v1`), runtime pack, model manifest, pipeline HCV-RAG (`hcv-rag@x.y.z`), dataset.

## 2. Kanal
| Kanal | Audiens | Distribusi |
|---|---|---|
| alpha | Pengembang/pembimbing | GitHub Releases pre-release, tidak ditautkan dari website |
| beta | Penguji UAT | Pre-release + halaman /download bagian "Beta" berlabel jelas |
| stable | Publik | Release + website |

## 3. Aset Rilis (penamaan Master Prompt §10)
`CiteNalar-win-x64.exe`, `CiteNalar-win-x64.msix` (opsional), `CiteNalar-macos-arm64.dmg`, `citenalar-runtime-<platform>-<ver>.tar.zst` (packs), `SHA256SUMS.txt`, `SHA256SUMS.txt.sig`, `release.json` (manifest update), `sbom.cdx.json`.
Aset untuk platform yang belum lulus uji **tidak diunggah**; website hanya menampilkan aset yang ada di API GitHub Releases (tanpa link fiktif).

## 4. Proses Rilis
1. Freeze → changelog (Keep a Changelog) → bump versi.
2. CI build semua target → test → sign → notarize → checksums → SBOM.
3. Draft release (otomatis) → **persetujuan manual pemilik proyek** (tidak ada deployment publik tanpa persetujuan).
4. Publish → website rebuild (GitHub Action trigger) → verifikasi halaman download.
5. Pasca rilis: smoke test unduh dari website di Windows & macOS.

## 5. Update di Aplikasi
Cek `release.json` terbaru → bandingkan SemVer → tampilkan notes → unduh → verifikasi SHA-256 + signature → backup DB → jalankan installer → migrasi → cek kompatibilitas model/runtime pack.

## 6. Estimasi Biaya Operasional (tahunan, perlu konfirmasi)
| Item | Estimasi | Kepastian |
|---|---|---|
| Domain .org | biaya registrar standar .org | ❓ cek registrar |
| Hosting website (GitHub Pages / Cloudflare Pages) | 0 (tier gratis) | ❓ cek kuota |
| GitHub repo + Actions (publik) | 0 | ❓ bila repo privat, menit macOS dikenai pengali |
| Apple Developer Program | 99 USD | ✅ |
| Windows code signing | 0 (unsigned/SignPath OSS) s.d. ratusan USD/tahun (CA komersial) | ❓ D3 |
| API akademik | 0 dalam batas gratis (OpenAlex 1 USD/hari kredit gratis per key pengguna) | ✅ |
| LLM API eksternal (hanya eksperimen M4/M5, opsional) | tergantung model & jumlah item | ❓ D7 |
| **Total minimum realistis** | **≈ 99 USD/tahun + domain** (jika Windows unsigned & repo publik) | |

## 7. Komunikasi
Changelog di website, release notes di GitHub, catatan keamanan di SECURITY.md (kanal pelaporan kerentanan).
