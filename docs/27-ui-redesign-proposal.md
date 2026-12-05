# 27 — Usulan Redesign UI/UX Desktop (Langkah 1–2: audit dan rancangan)

> Status: **disetujui 2026-12-05, diimplementasikan** — lihat [28](28-ui-redesign-report.md). Mockup: [canvas desain](https://claude.ai/artifact/C6AmEktDsWyxpooTk7WF8c) dengan 5 artboard (dashboard terang/gelap, pencarian tiga panel, verifikasi tiga panel, command palette). Semua angka di mockup adalah contoh tata letak; di aplikasi setiap angka berasal dari app.db atau AI Engine.

## 1. Audit (screenshot T470 + kode)

| # | Temuan | Dampak | Bukti |
|---|---|---|---|
| A1 | **Kartu AI Engine kosong saat engine sudah berjalan.** Health/hardware hanya diambil bila engine *Stopped* saat Dashboard dibuka. Bila layout sudah memulainya, kartu hanya berisi dua tombol. | Pengguna tidak tahu status engine (bug fungsional) | Screenshot; `Home.razor` `OnInitializedAsync` |
| A2 | Hierarki visual datar. Judul halaman tidak tampil di Dashboard (hanya subjudul); dua kartu sama bobotnya; ±60% layar kosong. | Tidak ada titik fokus; tampak seperti template admin | Screenshot |
| A3 | Font Inter dan Plus Jakarta Sans disebut di tema tetapi **tidak dibundel**, sehingga jatuh ke Segoe UI/sistem. | Identitas tipografi hilang; tampilan Windows dan macOS berbeda | `index.html` tanpa `@font-face`; CSP `font-src 'self'` |
| A4 | Tombol MudBlazor huruf kapital semua ("PERIKSA ULANG", "HENTIKAN"); tombol sekunder berupa teks tanpa batas. | Terasa default; aksi utama dan sekunder sulit dibedakan | Screenshot |
| A5 | Navigasi: grup selalu terbuka, ikon campuran (filled/outlined), tidak ada indikator aktif selain warna teks, sidebar tidak bisa dipersempit menjadi ikon. | Sidebar memakan 300 px | `MainLayout.razor` |
| A6 | App bar hanya berisi logo, nama proyek, dan toggle tema. Tidak ada breadcrumb, status engine/koneksi, atau pintasan. | Pengguna harus ke Dashboard untuk mengetahui status | Screenshot |
| A7 | Angka disajikan sebagai tabel dua kolom tanpa konteks ("Job verifikasi 4"), tanpa tautan ke detail. | Angka tidak bisa ditindaklanjuti | `Home.razor` |
| A8 | Pencarian dan verifikasi memakai layout satu kolom bertab. Detail publikasi dan bukti tersembunyi di tab/panel bawah. | Banyak bolak-balik; konteks klaim, metadata, dan bukti tidak terlihat bersamaan | `Search.razor`, `Verify.razor` |
| A9 | Aksesibilitas: fokus keyboard mengikuti default MudBlazor. Warna status sudah disertai ikon dan teks, tetapi kontras beberapa warna (teal-600 + putih = 3,7:1) belum lolos AA untuk teks kecil. | WCAG 2.2 AA belum terpenuhi | Lighthouse website; token |
| A10 | Tidak ada pintasan keyboard, command palette, status bar, atau preferensi tampilan yang diingat (selain tema). | Pengalaman desktop terasa seperti web | — |

## 2. Struktur navigasi yang diusulkan

Prinsip: **menu yang belum berfungsi tidak tampil sebagai menu aktif.**

| Grup | Item | Status |
|---|---|---|
| Ringkasan | Dashboard | ada → didesain ulang |
| Temukan | Pencarian akademik, Riwayat pencarian | ada → didesain ulang |
| Workspace | Proyek riset, Dokumen | ada → didesain ulang |
| Integritas riset | Verifikasi sitasi, Riwayat verifikasi | ada → didesain ulang |
| Sistem | Model AI, API akademik, **Pengaturan aplikasi**, **Log aktivitas**, Tentang | Pengaturan & Log aktivitas **dibuat** di redesign ini (sederhana, dari data nyata) |
| Direncanakan (lipat, nonaktif) | Profil penulis, Pustaka referensi, Evidence explorer, Analitik bibliometrik, Analitik sitasi, Laporan riset, Dataset, Eksperimen, Evaluasi model / ablasi | **tidak dibuat**; tampil sebagai daftar teks berlabel "direncanakan", tanpa tautan |

Catatan pemetaan dari brief:
- "Hallucination Detection" sama dengan Verifikasi sitasi (status *Diduga fabrikasi* adalah bagian dari verifikasi). Tidak dibuat menu terpisah agar tidak ada dua pintu untuk fitur yang sama.
- "Bibliometric Analysis" sudah ada sebagai tab di Pencarian (h/g/i10 dari satu sumber). Tetap di sana sampai ada halaman analitik sungguhan.
- Research Lab saat ini berupa CLI dan workflow CI untuk tesis, belum ada UI.

## 3. Dashboard: widget dan sumber datanya

| Widget | Sumber data nyata | Catatan |
|---|---|---|
| Sapaan, tanggal, workspace aktif, ringkasan | waktu lokal, `WorkspaceService`, job terakhir | Tanpa nama pengguna (tidak disimpan) |
| Aksi cepat (Cari, Proyek baru, Impor, Verifikasi) | navigasi | "View Research Analytics" tidak dibuat (belum ada halaman) |
| **Integritas sitasi**: bar distribusi 8 status + legenda | `verification_results` per workspace | Elemen utama dashboard |
| Strip angka: proyek aktif, dokumen, sitasi diverifikasi, job, perlu ditinjau, diduga fabrikasi | app.db | Setiap sel menaut ke halaman terkait |
| Proyek terbaru + progres verifikasi | projects, documents, job terakhir per proyek | — |
| Aktivitas terbaru (timeline) | stempel waktu nyata: proyek dibuat, dokumen diimpor, job mulai/selesai, pencarian dijalankan, model diunduh | Tanpa tabel log baru |
| AI Engine: status, uptime, cek terakhir, model + revisi + integritas, GPU, job aktif | `/v1/health`, `/v1/system/hardware`, `/v1/models`, `/v1/verify` | **RAM/CPU proses engine butuh endpoint kecil baru** `/v1/system/process` (psutil sudah ada). Tanpa itu ditulis "tidak tersedia". |
| Sumber akademik: status + jumlah permintaan 7 hari | `/v1/providers`, `/v1/providers/requests` | — |

**Tidak dibuat (tidak ada datanya):**
- *Total Publications* dan *Publication Trends*: hasil pencarian tidak disimpan. Keduanya butuh fitur Pustaka referensi.
- *Total Citations* di luar yang sudah diverifikasi.
- *Evidence Availability*: bisa dihitung dari `result_json` (cakupan bukti per sitasi). Masuk tahap UI-5 bila waktu cukup.

## 4. Design system

### Warna (brief diterapkan, dengan penyesuaian kontras)
| Token | Terang | Gelap |
|---|---|---|
| background | #F8FAFC | #0B1120 |
| surface | #FFFFFF | #111827 |
| surface-elevated | #F1F5F9 | #1E293B |
| border | #E2E8F0 | #334155 |
| text-primary | #0F172A | #F8FAFC |
| text-secondary | #64748B (4,6:1 di surface) | #94A3B8 |
| primary (teks, ikon, garis) | #0D9488 | #2DD4BF |
| primary-strong (isi tombol + teks putih) | **#0F766E** (5,5:1); #0D9488 + putih hanya 3,7:1 | #2DD4BF + teks #0F172A |
| accent | #14B8A6 | #14B8A6 |

### Warna status (perlu keputusan, lihat §7)
| Status | Usulan | Brief | Ikon |
|---|---|---|---|
| Didukung | hijau-teal #0F766E | hijau | check-circle |
| Tidak didukung | amber #B45309 | — | remove-circle |
| Bertentangan | merah #B91C1C | merah | cancel |
| Metadata tidak valid | oranye #C2410C | oranye | label-off |
| Sitasi tidak relevan | indigo #4F46E5 | — | link-off |
| Diduga fabrikasi | ungu #7E22CE | ungu | gpp-maybe |
| Tidak terverifikasi | abu #64748B | abu | help |
| Bukti tidak cukup | abu muda #94A3B8 (garis) | **amber** | hourglass |

Usulan: kedua status abstain tetap di keluarga abu-abu, karena keduanya **bukan tuduhan**. Amber dipakai untuk *Tidak didukung*, yang memang meminta tindakan. Setiap status selalu tampil dengan ikon dan label.

### Tipografi, ruang, bentuk
- Inter (UI, 14 px dasar), Plus Jakarta Sans (judul halaman, angka utama), JetBrains Mono (DOI, ID, skor, revisi model). Ketiganya dibundel lokal sebagai woff2 berlisensi OFL; tanpa CDN, karena aplikasi harus berjalan offline.
- Skala: 12 / 13 / 14 / 16 / 20 / 28 px. Grid ruang 4/8 px. Radius: 8 kontrol, 12–14 kartu/panel, 16 dialog.
- Elevasi: garis 1 px dan permukaan berlapis. Bayangan hanya untuk overlay (dialog, palette, menu).
- Gerak: 120–180 ms untuk hover/expand; dimatikan oleh `prefers-reduced-motion`.
- Tombol tanpa huruf kapital semua (`TextTransform: none`).

Token tetap dari `design-system/tokens/tokens.json`, dibangkitkan ke `DesignTokens.cs` + `tokens.css`, satu sumber untuk desktop dan website.

## 5. Komponen
Dibuat di `Components/Shared` dan `Components/Layout`, dengan CSS isolation:
- **Layout:** AppShell, AppSidebar (lebar/ringkas, diingat via `Preferences`), AppHeader (breadcrumb, pemilih workspace, status koneksi, pill engine, notifikasi lokal, tema, pengaturan), AppStatusBar, CommandPalette (Ctrl/⌘ K), PageHeader.
- **Status:** CitationStatusBadge (pengganti StatusChip), StatusDistributionBar, ProviderStatusIndicator, AIEngineStatusCard.
- **Dashboard:** DashboardMetricStrip, ResearchProjectList, ResearchActivityTimeline.
- **Pencarian:** AcademicSearchBar, AcademicProviderSelector, PublicationResultRow, PublicationDetailPanel.
- **Verifikasi:** CitationListItem, ClaimContextView, MetadataCheckTable, VerificationResultCard, EvidenceCard, DecisionTrace.
- **Keadaan:** EmptyState, LoadingState (MudSkeleton), ErrorState, ResizablePanels (pemisah yang bisa diseret, lebar diingat).

Grafik memakai SVG ringan buatan sendiri (bar distribusi, bar mini), dengan `role="img"` dan deskripsi teks, bukan MudChart. Pertimbangannya: kontrol penuh atas warna status dan aksesibilitas, serta risiko lebih kecil di MudBlazor 9. Beberapa komponennya sudah terbukti bermasalah di proyek ini, misalnya MudStepper dan HierarchyColumn.

## 6. Rencana implementasi (setelah disetujui)
| Tahap | Isi | Uji |
|---|---|---|
| UI-1 | Token + tema MudBlazor baru (terang/gelap), font dibundel, tombol non-kapital, fokus terlihat | build 3 OS; kontras dicek otomatis dari token |
| UI-2 | AppShell: sidebar ringkas, header, status bar, breadcrumb, command palette, preferensi tersimpan | tes unit untuk pencarian palette dan preferensi |
| UI-3 | Dashboard baru + perbaikan bug A1 + endpoint `/v1/system/process` | tes .NET untuk agregasi dashboard; tes engine untuk endpoint |
| UI-4 | Pencarian tiga panel | regresi fungsi pencarian (riwayat, bibliometrik, dedup) |
| UI-5 | Verifikasi tiga panel + Riwayat verifikasi | regresi alur 5 langkah; tes integrasi yang ada |
| UI-6 | Proyek, Dokumen, Model AI, API akademik, Pengaturan, Log aktivitas, Tentang | — |
| QA | Screenshot terang/gelap di 1280×720, 1440×900, 1920×1080 (runner Windows/macOS); uji keyboard; package-windows/macos dijalankan ulang | Anda menguji ulang di T470 |

Yang tidak berubah: API engine (kecuali satu endpoint baru), app.db (tanpa migrasi), logika verifikasi, alur dan data yang ada.

## 7. Keputusan yang dibutuhkan
1. Warna dua status abstain: abu-abu (usulan) atau amber untuk *Bukti tidak cukup* (brief)?
2. Menu yang belum ada: daftar "Direncanakan" berlabel (usulan) atau disembunyikan sepenuhnya?
3. Tagline: "Discover. Verify. Reason." (brief) menggantikan "Verify. Discover. Trust." di aplikasi dan website?
4. Persetujuan untuk mulai implementasi tahap UI-1 sampai UI-6.
