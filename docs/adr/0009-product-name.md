# ADR-0009: Nama produk "CiteNalar" (menggantikan nama kerja "VeriCite")

- Status: **Accepted** (keputusan pengguna D1) · Tanggal: 2026-12-05

## Konteks
1. Nama kerja "VeriCite" sudah dipakai oleh layanan deteksi plagiarisme yang diakuisisi Turnitin pada Februari 2018.
2. Liu, Zhou, Portet, Labbé (Univ. Grenoble Alpes) merilis preprint 28 Nov 2026 yang menamai taksonomi + dataset + benchmark verifikasi sitasi mereka "VeriCite". Bidangnya sama dengan tesis ini, dan benchmark itu kemungkinan akan dikutip/dipakai.

## Keputusan
Produk bernama **CiteNalar** ("Cite" + "Nalar", bahasa Indonesia untuk penalaran — sesuai pendekatan verifikasi berbasis inferensi/NLI).

| Identitas | Nilai baru |
|---|---|
| Nama produk | CiteNalar |
| Repository | `citenalar` |
| Namespace .NET | `CiteNalar` (`CiteNalar.Desktop`, `CiteNalar.Domain`, `CiteNalar.Application`, `CiteNalar.Infrastructure`, `CiteNalar.Shared`, `CiteNalar.Tests`) |
| Paket Python / proses engine | `citenalar_engine` / `citenalar-engine` |
| Domain target | `citenalar.org` (usulan; belum diverifikasi) |
| Installer | `CiteNalar-win-x64.exe`, `CiteNalar-win-arm64.exe`, `CiteNalar-win-x64.msix`, `CiteNalar-macos-x64.dmg`, `CiteNalar-macos-arm64.dmg` |
| Prefix komponen UI | `Cn` (mis. `CnStatusBadge`) |
| Tagline | *Discover. Verify. Reason.* — diubah pengguna pada 2026-12 (semula *Verify. Discover. Trust.*; docs/27) |

Penulisan resmi: **CiteNalar** (C dan N kapital). Bentuk lowercase `citenalar` untuk domain, repo, dan paket.

## Verifikasi yang sudah & belum dilakukan
- ✅ Pencarian web 2026-12-05 untuk "CiteNalar": tidak ada produk, paper, atau proyek bernama sama yang ditemukan.
- ❓ Pemeriksaan merek resmi: PDKI/DJKI (Indonesia), WIPO Global Brand Database, USPTO — **wajib sebelum branding publik**.
- ❓ Ketersediaan `citenalar.org` (dan opsional `citenalar.com`, `citenalar.id`) — cek di registrar.
- ❓ Ketersediaan nama organisasi/repo `citenalar` di GitHub.

## Konsekuensi
+ Tidak bertabrakan dengan merek Turnitin maupun benchmark Liu et al.; penguji tesis tidak tertukar antara aplikasi dan benchmark.
+ Identitas yang khas Indonesia, masih mudah dibaca audiens global.
− Penutur non-Indonesia tidak langsung menangkap arti "Nalar" → halaman About menjelaskan asal nama.
− Konsep logo "V" dari Phase 0 tidak berlaku → diganti (lihat 10 §1).
