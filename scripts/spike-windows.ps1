<#
.SYNOPSIS
  Spike kompatibilitas Phase 1 CiteNalar di Windows (CN-002, CN-003, CN-004).

.DESCRIPTION
  Menjalankan, berurutan:
    1. Cek prasyarat (.NET 10 SDK, workload MAUI, uv).
    2. AI Engine: uv sync + pytest + spike ML pack (torch/faiss/transformers/parser).
    3. .NET: dotnet test (termasuk integrasi nyata .NET -> engine Python).
    4. Build aplikasi desktop MAUI untuk Windows.
  Hasil ditulis ke spike-results\windows-<tanggal>.md. Kirim file itu kembali.
  Skrip TIDAK mengunggah apa pun dan tidak membaca API key.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\spike-windows.ps1
  powershell -ExecutionPolicy Bypass -File scripts\spike-windows.ps1 -SkipMl   # lewati unduhan torch (~200 MB+)
#>
param(
    [switch]$SkipMl,
    [switch]$LaunchApp
)

$ErrorActionPreference = "Continue"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Stamp = Get-Date -Format "yyyyMMdd-HHmm"
$OutDir = Join-Path $Root "spike-results"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$Report = Join-Path $OutDir "windows-$Stamp.md"
$Results = [System.Collections.Generic.List[object]]::new()

function Add-Result([string]$Step, [bool]$Ok, [string]$Detail) {
    $Results.Add([pscustomobject]@{ Step = $Step; Ok = $Ok; Detail = $Detail })
    $mark = if ($Ok) { "OK  " } else { "FAIL" }
    Write-Host "[$mark] $Step - $Detail"
}

function Run([string]$Step, [string]$WorkDir, [scriptblock]$Block) {
    Push-Location $WorkDir
    try {
        $out = & $Block 2>&1 | Out-String
        $ok = ($LASTEXITCODE -eq 0)
        $tail = ($out -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 8) -join "`n"
        Add-Result $Step $ok $tail
        return $out
    } finally { Pop-Location }
}

# --- 0. Sistem ---
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$ramGb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$sys = "$($os.Caption) build $($os.BuildNumber) | $($cpu.Name) ($($cpu.NumberOfCores)C/$($cpu.NumberOfLogicalProcessors)T) | RAM $ramGb GB | arch $env:PROCESSOR_ARCHITECTURE"
Write-Host $sys

# --- 1. Prasyarat ---
$sdks = (& dotnet --list-sdks 2>$null) -join "; "
Add-Result "dotnet SDK 10.x" ($sdks -match "^10\.|; 10\.") ($(if ($sdks) { $sdks } else { "dotnet tidak ditemukan - pasang .NET 10 SDK" }))
$workloads = (& dotnet workload list 2>$null) -join " "
Add-Result "MAUI workload" ($workloads -match "maui") ($(if ($workloads -match "maui") { "terpasang" } else { "jalankan: dotnet workload install maui-windows" }))
$uv = (& uv --version 2>$null)
Add-Result "uv" ([bool]$uv) ($(if ($uv) { $uv } else { "pasang uv: https://docs.astral.sh/uv/getting-started/installation/" }))

# --- 2. AI Engine ---
$Engine = Join-Path $Root "ai-engine"
if ($SkipMl) {
    Run "engine: uv sync (core)" $Engine { uv sync --locked } | Out-Null
} else {
    Run "engine: uv sync (core + ML pack + parser)" $Engine { uv sync --locked --extra ml --extra docs } | Out-Null
}
Run "engine: pytest (handshake, token, watchdog)" $Engine { uv run pytest } | Out-Null
if (-not $SkipMl) {
    $spikeJson = Run "engine: spike ML pack (torch/faiss/transformers/pdf/docx)" $Engine { uv run python -m app.spike }
    $spikeJson | Set-Content -Encoding utf8 (Join-Path $OutDir "windows-$Stamp-spike.json")
}

# --- 3. .NET tests (termasuk integrasi .NET -> engine nyata) ---
$env:CITENALAR_ENGINE_PYTHON = Join-Path $Engine ".venv\Scripts\python.exe"
$env:CITENALAR_ENGINE_DIR = $Engine
Run "dotnet test (domain, handshake, EF Core SQLite, integrasi engine)" $Root {
    dotnet test desktop\CiteNalar.Tests\CiteNalar.Tests.csproj -c Release --logger "console;verbosity=normal"
} | Out-Null

# --- 4. Build desktop MAUI ---
Run "build desktop MAUI (net10.0-windows)" $Root {
    dotnet build desktop\CiteNalar.Desktop\CiteNalar.Desktop.csproj -f net10.0-windows10.0.19041.0 -c Debug
} | Out-Null

# --- Laporan ---
$lines = @("# Spike Windows - CiteNalar Phase 1", "", "- Waktu: $(Get-Date -Format o)", "- Sistem: $sys", "", "| Langkah | Hasil | Detail |", "|---|---|---|")
foreach ($r in $Results) {
    $d = ($r.Detail -replace "\|", "/" -replace "`r?`n", "<br>")
    if ($d.Length -gt 600) { $d = $d.Substring(0, 600) + "…" }
    $lines += "| $($r.Step) | $(if ($r.Ok) { 'OK' } else { 'FAIL' }) | $d |"
}
$lines += ""
$lines += "## Uji manual aplikasi"
$lines += "- [ ] Jendela CiteNalar terbuka, tema MudBlazor tampil"
$lines += "- [ ] Dashboard: kartu 'AI Engine lokal' berstatus berjalan + tabel health/hardware terisi"
$lines += "- [ ] Tombol 'Hentikan' lalu 'Jalankan engine' berfungsi"
$lines += "- [ ] Setelah aplikasi ditutup, tidak ada proses python.exe CiteNalar yang tersisa (Task Manager)"
$lines | Set-Content -Encoding utf8 $Report
Write-Host "`nLaporan: $Report"

if ($LaunchApp) {
    Write-Host "Menjalankan aplikasi (env engine sudah diset untuk sesi ini)…"
    dotnet build desktop\CiteNalar.Desktop\CiteNalar.Desktop.csproj -t:Run -f net10.0-windows10.0.19041.0
}
