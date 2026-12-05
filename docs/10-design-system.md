# 10 — Design System

> Status: Draft Phase 0 · Sumber kebenaran token: `design-system/tokens/tokens.json` (format W3C Design Tokens), di-generate ke CSS variables (website) dan `MudTheme` (desktop).

## 1. Brand
- Nama: **CiteNalar** (ADR-0009) · Tagline: *Discover. Verify. Reason.*
- Kepribadian: Professional, Intelligent, Trustworthy, Scientific, Minimalist.
- Wordmark: "Cite" (Plus Jakarta Sans 600, navy/putih) + "Nalar" (Plus Jakarta Sans 700, Academic Teal). Perbedaan bobot dan warna menandai dua makna nama: sitasi dan penalaran.
- **Logo (konsep orisinal, belum digambar):** huruf "C" terbuka yang dibentuk dari tanda kurung siku sitasi `[`. Di dalam bukaannya ada tiga titik bukti yang tersambung garis ke satu titik kesimpulan berwarna Trust Green (alur premis → kesimpulan, yaitu "nalar"). Varian: full-color (Teal → Trust Green), mono putih, mono navy. Favicon: monogram saja pada kotak membulat Midnight Navy. Tidak memakai elemen dari logo Celah, Publish or Perish, Turnitin, atau penyedia data mana pun.

## 2. Warna

| Token | Hex | Penggunaan |
|---|---|---|
| `color.navy.900` (Midnight Navy) | #0B192C | Latar dark mode, header, teks utama light mode |
| `color.teal.600` (Academic Teal) | #0D9488 | Primary action, link, fokus |
| `color.teal.400` (Trust Green) | #2DD4BF | Aksen, status Supported, primary di dark mode |
| `color.slate.500` (Slate Gray) | #64748B | Teks sekunder (dark bg), border, status netral |
| `color.white.50` (Soft White) | #F8FAFC | Latar light mode, teks di dark mode |

Status (diusulkan, uji kontras di Phase 5):
| Token | Hex | Catatan |
|---|---|---|
| `status.supported` | #0D9488 (light) / #2DD4BF (dark) | |
| `status.unsupported` | #B45309 | amber 700 |
| `status.contradictory` | #B91C1C | red 700 |
| `status.metadata` | #C2410C | orange 700 |
| `status.irrelevant` | #6D28D9 | violet 700 |
| `status.fabricated` | #7F1D1D | red 900 |
| `status.neutral` | #475569 | slate 600 (lebih gelap dari #64748B untuk teks di latar terang) |

**Catatan kontras (perlu diverifikasi dengan tool):** Trust Green #2DD4BF dan Slate #64748B di atas Soft White kemungkinan **tidak** memenuhi 4.5:1 untuk teks kecil → dipakai sebagai aksen/latar badge (dengan teks navy), bukan warna teks body di light mode.

## 3. Tipografi
| Token | Font | Ukuran/line-height | Pemakaian |
|---|---|---|---|
| `font.display` | Plus Jakarta Sans 700 | 32/40 | Hero website, judul halaman |
| `font.h1` | Plus Jakarta Sans 600 | 24/32 | |
| `font.h2` | Plus Jakarta Sans 600 | 20/28 | |
| `font.body` | Inter 400 | 14/22 (desktop), 16/26 (web) | |
| `font.small` | Inter 400 | 12/18 | metadata, caption |
| `font.mono` | JetBrains Mono / system mono ❓lisensi | 13/20 | DOI, ID, query |

Kedua font berlisensi SIL OFL (verifikasi saat bundling); di-bundle lokal (tanpa Google Fonts CDN di desktop, demi offline & privasi).

## 4. Spacing, Radius, Elevation
- Spacing scale (px): 0, 2, 4, 8, 12, 16, 24, 32, 48, 64.
- Radius: `sm` 4, `md` 8, `lg` 12, `full` 9999.
- Elevation: 0 (flat), 1 (card), 2 (popover), 3 (dialog). Dark mode memakai border alih-alih bayangan berat.

## 5. Komponen Dasar (pemetaan MudBlazor)
| Komponen CiteNalar | MudBlazor | Catatan |
|---|---|---|
| CnStatusBadge | MudChip | ikon + teks + warna status |
| CnProviderChip | MudChip + MudTooltip | kategori + status akses |
| CnResultGrid | MudDataGrid | virtualisasi, column chooser |
| CnEvidenceCard | MudCard | highlight kalimat bukti, skor |
| CnJobTray | MudPopover + MudProgressLinear | |
| CnConsentDialog | MudDialog | untuk kirim data eksternal |
| CnEmptyState | custom | ilustrasi garis sederhana |

## 6. Mode Terang/Gelap
Dua `MudTheme` palette dari token yang sama; website memakai `prefers-color-scheme` + toggle tersimpan di localStorage.

## 7. Konsistensi Website ↔ Desktop
`design-system/tokens/tokens.json` → build script → `website/src/styles/tokens.css` + `desktop/CiteNalar.Desktop/Theme/CiteNalarTheme.g.cs`. Perubahan token hanya di satu tempat.
