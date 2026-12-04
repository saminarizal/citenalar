# ADR-0001: Desktop dengan .NET 10 MAUI Blazor Hybrid + MudBlazor

- Status: **Accepted (sesuai Master Prompt)** · Tanggal: 2026-12-05

## Konteks
Master Prompt menetapkan .NET 10, MAUI Blazor Hybrid, MudBlazor; target Windows & macOS dari satu codebase.

## Keputusan
Gunakan .NET 10 (LTS, EOS 14 Nov 2028) + .NET MAUI 10 (EOS 11 May 2027) + MudBlazor 9.x (Full Support .NET 10). Windows: WinUI 3 unpackaged (EXE) default; MSIX opsional. macOS: Mac Catalyst arm64.

## Konsekuensi
+ Satu codebase Razor untuk UI; reuse komponen dengan pola web.
− Siklus dukungan MAUI lebih pendek dari .NET → wajib rencana upgrade ke MAUI 11 sebelum Mei 2027.
− Build macOS butuh Mac/Xcode (CI macOS runner).
− Bergantung WebView2 (Windows) & WKWebView (macOS).

## Alternatif yang dipertimbangkan
Avalonia (lintas platform termasuk Linux, tapi bukan stack yang ditetapkan), Electron/Tauri (bukan .NET), WPF+Blazor (Windows saja).
