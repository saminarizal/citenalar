# 17 — Testing Strategy

> Status: Draft Phase 0

## 1. Piramida & Alat

| Level | .NET | Python | Website | Kapan |
|---|---|---|---|---|
| Unit | xUnit + FluentAssertions + NSubstitute | pytest + hypothesis | Vitest | setiap commit |
| Integration | EF Core SQLite in-memory/file; WebApplicationFactory tidak relevan → test client ke engine nyata | pytest + httpx AsyncClient | — | setiap PR |
| API / Contract | client ter-generate vs `openapi.yaml` | schemathesis | — | setiap PR |
| Provider (recorded) | — | VCR.py cassettes | — | setiap PR |
| **Live API** | — | pytest marker `live` (kredensial di GitHub Secrets) | — | terjadwal (mingguan) + sebelum rilis |
| AI model | — | regression set kecil (NLI/embedding output deterministik toleransi) | — | PR yang menyentuh model |
| UI | bUnit (komponen Razor) | — | Playwright | PR |
| E2E desktop | Appium/WinAppDriver ❓ atau skrip manual terstruktur (MVP) | — | — | sebelum rilis |
| Cross-platform | build matrix Windows/macOS | wheel import test per platform | — | setiap PR (build), rilis (uji manual) |
| Security | CodeQL, `dotnet list package --vulnerable` | pip-audit, bandit | npm audit | setiap PR |
| Performance | BenchmarkDotNet (bagian kritis) | pytest-benchmark | Lighthouse | per milestone |
| Installer | instal/uninstal bersih di VM Windows; DMG di Mac nyata | — | — | rilis |
| Regression | seluruh suite | seluruh suite | — | rilis |
| UAT | skenario dengan 3–5 pengguna (mahasiswa/dosen) | — | — | Phase 9 |

## 2. Aturan
- Mock **hanya** untuk unit/isolated test; status "integrasi berhasil" hanya dari live test yang tercatat (tanggal, provider, hasil).
- Setiap item backlog memiliki acceptance criteria Given/When/Then (21).
- Coverage target domain/application/engine core ≥ 70% (indikator, bukan tujuan).
- Test data: fixtures sintetis + publikasi OA; tanpa dokumen privat pengguna.

## 3. Test Matrix Platform (rilis)

| Platform | Build CI | Smoke test | Full manual |
|---|---|---|---|
| Windows 11 x64 | ✅ | ✅ (runner) | ✅ (T470) |
| Windows 10 x64 | ✅ | — | VM |
| macOS 15+ arm64 | ✅ (macos runner) | ✅ (runner, tanpa GUI interaktif) | **Wajib Mac fisik** sebelum menyatakan dukungan |

## 4. Definition of Test-Done per Fitur
Unit hijau · contract hijau · (bila provider) recorded + live test sekali lulus · a11y check halaman terkait · dokumentasi diperbarui.
