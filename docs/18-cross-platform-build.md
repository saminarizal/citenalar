# 18 — Cross-Platform Build

> Status: Draft Phase 0 · Tidak ada platform yang dinyatakan "didukung" sebelum build + uji lulus.

## 1. Target Build

| Target | RID | Runtime AI | Installer | Status rencana |
|---|---|---|---|---|
| Windows x64 | `win-x64` | CPython 3.12 + torch CPU (CUDA opsional pack terpisah) | EXE Inno Setup per-pengguna, unpackaged ✅ CI (Phase 7) | MVP |
| Windows ARM64 | `win-arm64` | faiss-cpu tersedia; torch win-arm64 ❓ | — | Ditunda |
| macOS Apple Silicon | `maccatalyst-arm64` | CPython 3.12 + torch (MPS) | DMG ad-hoc ✅ CI (Phase 7); notarisasi ❌ (D3/D4) | MVP-build |
| macOS Intel | `maccatalyst-x64` | **torch tidak tersedia > 2.2.x** | — | Tidak direkomendasikan (D2) |

## 2. Prasyarat Build
- Windows: Visual Studio 2022/2026 ❓ atau .NET 10 SDK + workload `maui`; Windows App SDK; WebView2 runtime di mesin target.
- macOS: Xcode versi yang didukung .NET 10 MAUI (bindings Xcode 26.0 menurut release notes dotnet/macios); sertifikat Developer ID Application + Installer; `notarytool` credentials.

## 3. GitHub Actions

**Implementasi Phase 7:** `package-windows.yml` dan `package-macos.yml` (manual). Isinya: build engine pack → smoke → tes .NET→runtime terbundel → publish/build aplikasi → installer/DMG → uji instal & jalankan → SHA256SUMS. Detail dan hasilnya ada di docs/phase7-report.md. Sketsa awal di bawah ini dipertahankan sebagai acuan.

```yaml
# .github/workflows/build-windows.yml (sketsa)
jobs:
  build:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@<sha>
      - uses: actions/setup-dotnet@<sha>  { dotnet-version: '10.0.x' }
      - run: dotnet workload install maui-windows
      - run: dotnet publish desktop/CiteNalar.Desktop -f net10.0-windows10.0.19041.0 -c Release -p:RuntimeIdentifierOverride=win-x64 -p:WindowsPackageType=None
      - run: ./scripts/build-engine.ps1 -Target win-x64   # python-build-standalone + uv sync --frozen
      - run: ./scripts/make-installer.ps1
      - run: ./scripts/sha256sums.ps1
```
```yaml
# .github/workflows/build-macos.yml (sketsa)
jobs:
  build:
    runs-on: macos-15      # arm64
    steps:
      - run: dotnet workload install maui
      - run: dotnet publish desktop/CiteNalar.Desktop -f net10.0-maccatalyst -c Release -p:RuntimeIdentifier=maccatalyst-arm64
      - run: ./scripts/build-engine.sh maccatalyst-arm64
      - run: ./scripts/codesign-all.sh   # sign .so/.dylib engine + app, hardened runtime
      - run: ./scripts/notarize.sh       # xcrun notarytool submit --wait; stapler staple
      - run: ./scripts/make-dmg.sh && ./scripts/sha256sums.sh
```

Runner Intel `macos-13` sudah dipensiunkan (4 Des 2025); `macos-15-intel` adalah image x86_64 terakhir dengan dukungan sampai sekitar Agustus 2027 — tidak cukup untuk rencana jangka panjang macOS Intel.

## 4. Packaging AI Engine (ADR-0004)
1. Unduh CPython standalone (dipin versi + SHA-256).
2. `uv sync --frozen` ke folder `engine/` (relocatable).
3. Pisahkan **core pack** (FastAPI, httpx, parser, BM25) dan **ML pack** (torch, transformers, sentence-transformers, faiss) sebagai arsip bertanda tangan.
4. Model diunduh terpisah via Model Management.
5. Strip test/data tidak perlu; ukur ukuran setiap pack dan catat di release notes.

## 5. Code Signing
| Platform | Opsi | Catatan |
|---|---|---|
| macOS | Developer ID + notarization | 99 USD/tahun; semua binary nested (Python `.so`) harus ditandatangani hardened runtime |
| Windows | (a) CA komersial OV/EV (b) SignPath Foundation untuk OSS ❓kelayakan (c) unsigned + panduan SmartScreen | Azure Artifact Signing Public Trust tidak tersedia untuk individu di luar AS/Kanada dan organisasi di luar daftar negara tertentu |

## 6. Verifikasi Kompatibilitas (Phase 1 spike)
- [ ] Hello-world MAUI Blazor Hybrid + MudBlazor 9 build & run di T470 (Windows 11).
- [ ] Build `maccatalyst-arm64` di runner `macos-15`; artefak bisa dibuka di Mac nyata.
- [ ] Engine spawn + handshake + shutdown di kedua OS.
- [ ] `import torch, faiss, transformers` di runtime terbundel pada kedua target.
- [ ] SecureStorage baca/tulis di Windows unpackaged & Mac Catalyst.
- [x] Ukur ukuran installer & pack (Phase 7: Windows installer 352 MiB, DMG 647 MiB; lihat docs/phase7-report.md).
