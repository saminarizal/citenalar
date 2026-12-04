# Phase 1 — Panduan Spike Kompatibilitas

Tujuan: membuktikan (bukan mengasumsikan) bahwa stack berjalan di perangkat nyata sebelum fitur dibangun. Gate keluar Phase 1 (docs/20): spike lulus di Windows dan build macOS di CI hijau.

| ID | Spike | Di mana dibuktikan |
|---|---|---|
| CN-002 | MAUI Blazor Hybrid + MudBlazor 9 build & jalan | Windows: T470 · macOS: CI build saja (uji Mac nyata = D4) |
| CN-003 | Engine spawn → handshake → token → shutdown | pytest engine (CI 3 OS) + `dotnet test` integrasi (CI 3 OS) + aplikasi di T470 |
| CN-004 | Runtime Python + `import torch, faiss, transformers` + parser | CI `spike-ml` (Windows, macOS arm64) + T470 |

## A. Prasyarat di Windows (T470)
1. **.NET 10 SDK** — https://dotnet.microsoft.com/download/dotnet/10.0
2. **Workload MAUI**: `dotnet workload install maui-windows` (atau Visual Studio dengan workload ".NET Multi-platform App UI")
3. **uv** (pengelola Python): PowerShell → `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
4. **Git**, lalu `git clone https://github.com/saminarizal/citenalar`
5. WebView2 Runtime (biasanya sudah ada di Windows 11)

## B. Jalankan spike
```powershell
cd citenalar
powershell -ExecutionPolicy Bypass -File scripts\spike-windows.ps1            # lengkap (unduh torch CPU)
powershell -ExecutionPolicy Bypass -File scripts\spike-windows.ps1 -SkipMl    # cepat, tanpa ML pack
powershell -ExecutionPolicy Bypass -File scripts\spike-windows.ps1 -LaunchApp # + buka aplikasi
```
Hasil: `spike-results\windows-<tanggal>.md` (+ `-spike.json`). Folder `spike-results/` di-.gitignore (berisi info sistem Anda); kirim isinya lewat chat.

## C. Menjalankan aplikasi secara manual
```powershell
$env:CITENALAR_ENGINE_PYTHON = "$PWD\ai-engine\.venv\Scripts\python.exe"
$env:CITENALAR_ENGINE_DIR    = "$PWD\ai-engine"
dotnet build desktop\CiteNalar.Desktop\CiteNalar.Desktop.csproj -t:Run -f net10.0-windows10.0.19041.0
```
Tanpa dua variabel itu, Dashboard menampilkan "Engine belum dikonfigurasi" (perilaku yang benar; Phase 7 memakai runtime terbundel).

## D. Risiko yang sedang diuji
- **Process.Start di Mac Catalyst.** Aplikasi Mac Catalyst berbasis UIKit; dukungan `System.Diagnostics.Process` untuk menjalankan engine perlu dibuktikan di Mac nyata. Bila gagal → alternatif: helper launcher native (NSTask) atau XPC; dicatat sebagai ADR baru.
- **Xcode di runner CI** harus sesuai versi yang diminta MAUI 10; workflow memilih Xcode terbaru yang tersedia.
- **Torch CPU di Windows** — ukuran unduhan besar; catat waktu & ukuran untuk ADR-0004.
