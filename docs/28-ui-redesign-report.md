# 28 — Redesign UI/UX Desktop: design system dan laporan implementasi

> Melanjutkan [27 — usulan](27-ui-redesign-proposal.md). Disetujui pengguna pada 2026-12-05 dengan keputusan:
> (1) status abstain abu-abu, (2) fitur yang belum ada tampil di daftar "Direncanakan" tanpa tautan,
> (3) tagline *Discover. Verify. Reason.*, (4) implementasi UI-1 sampai UI-6. Branch: `feat/ui-redesign`.

## 1. Design system

### Sumber tunggal
`design-system/tokens/tokens.json` → `node design-system/build-tokens.mjs` membangkitkan `DesignTokens.g.cs` (MudTheme) serta `tokens.css` untuk desktop dan website. Generator **gagal** bila ada pasangan teks/latar di bawah 4,5:1 (24 pasangan diperiksa: teks, primer, dan semua warna status di permukaan terang dan gelap).

### Peran warna
CSS di `wwwroot/css/app.css` tidak memakai heksadesimal langsung. Komponen memakai peran semantik yang berganti mengikuti kelas `.cn-light` / `.cn-dark` di akar layout:

| Peran | Kegunaan |
|---|---|
| `--cn-bg`, `--cn-surface`, `--cn-elevated`, `--cn-border` | latar, panel, permukaan sekunder, garis |
| `--cn-text`, `--cn-text-2` | teks utama dan sekunder |
| `--cn-primary`, `--cn-primary-strong`, `--cn-primary-soft`, `--cn-on-primary` | aksen, isi tombol, latar terpilih, teks di atas tombol |
| `--cn-st-*` | warna teks status (terang/gelap berbeda agar tetap AA) |
| `--cn-st-insufficient-fill` | isi grafik untuk *Bukti tidak cukup* (bukan teks) |

### Status verifikasi
Setiap status selalu tampil dengan **ikon + label + warna** (`StatusChip`, nama komponen di brief: CitationStatusBadge):

| Status | Ikon | Terang | Gelap |
|---|---|---|---|
| Didukung | CheckCircle | #0F766E | #2DD4BF |
| Tidak didukung | RemoveCircle | #B45309 | #FBBF24 |
| Bertentangan | Cancel | #B91C1C | #F87171 |
| Metadata tidak valid | LabelOff | #C2410C | #FB923C |
| Sitasi tidak relevan | LinkOff | #4F46E5 | #A5B4FC |
| Diduga fabrikasi | GppMaybe | #7E22CE | #D8B4FE |
| Tidak terverifikasi | HelpOutline | #64748B | #94A3B8 |
| Bukti tidak cukup | HourglassEmpty | teks #475569, isi #94A3B8 bergaris | #CBD5E1 |

### Tipografi dan bentuk
- Inter (UI, 14 px), Plus Jakarta Sans (judul, angka utama), JetBrains Mono (DOI, ID, skor, revisi). Font variabel woff2 subset latin + latin-ext dibundel di `wwwroot/fonts` (±300 KB, lisensi OFL 1.1 disertakan), jadi tidak bergantung pada CDN.
- Skala 11 / 12 / 13 / 14 / 15 / 16 / 20 / 26 px; angka memakai `tabular-nums`.
- Radius 8 (kontrol), 12 (panel), 14 (palette), 16 (dialog). Tidak ada bayangan kecuali overlay.
- Tombol tanpa huruf kapital semua. Fokus keyboard selalu terlihat (garis 2 px warna primer).
- `prefers-reduced-motion` mematikan transisi dan animasi.

### Komponen
| Komponen | Berkas | Catatan |
|---|---|---|
| AppSidebar, AppHeader, AppStatusBar, CommandPalette, NavCatalog | `Components/Layout` | struktur navigasi di satu tempat (NavCatalog) |
| PageHeader, Panel, EmptyState | `Components/Shared` | `<h1>` per halaman menjadi target fokus navigasi |
| StatusChip, StatusDistributionBar, ProviderStatusIndicator | `Components/Shared` | |
| AIEngineStatusCard, ActivityTimeline | `Components/Shared` | |
| ThreePane | `Components/Shared` | pemisah: seret atau panah ←/→; lebar disimpan per halaman |
| VerificationWorkspace, ClaimContextView, VerificationResultCard, EvidenceCard | `Components/Shared` | menggantikan EvidencePanel |
| BrandMark | `Components/Shared` | logo dari `website/public/favicon.svg` |

Layanan UI: `EngineMonitor` (satu sumber status engine, pemeriksaan 15 detik), `UiPreferences` (tema, sidebar, lebar panel di MAUI Preferences), `NotificationCenter` (notifikasi sesi, tidak disimpan). Logika yang bisa diuji tanpa UI ada di Application: `DashboardService`, `CommandSearch`.

### Pintasan keyboard
| Pintasan | Aksi |
|---|---|
| Ctrl K / ⌘ K | command palette (tindakan, halaman, proyek, hasil verifikasi terbaru) |
| Ctrl B / ⌘ B | persempit/perlebar sidebar |
| Ctrl Enter | jalankan pencarian dari kotak kueri |
| ↑ ↓ Enter Esc | navigasi di palette |
| ← → pada pemisah panel | ubah lebar panel |

## 2. Sebelum → sesudah

| Area | Sebelum (screenshot T470) | Sesudah |
|---|---|---|
| Dashboard | 2 kartu (tabel 3 angka; kartu engine hanya 2 tombol) | sapaan dan ringkasan, aksi cepat, bar integritas sitasi 8 status, kartu engine lengkap, 6 angka bertaut, proyek terbaru dengan progres, timeline aktivitas, status dan volume permintaan sumber akademik |
| Navigasi | grup selalu terbuka, 300 px, ikon campuran | 248 px atau 64 px (diingat), indikator aktif, tooltip saat ringkas, satu keluarga ikon, daftar "Direncanakan" |
| Header | logo, nama proyek, tombol tema | breadcrumb, palette, pemilih workspace, status internet, pill engine dengan menu, notifikasi, menu tema (sistem/terang/gelap), pengaturan |
| Pencarian | satu kolom, tab, datagrid | tiga panel: kueri & filter, daftar hasil dengan urutan, detail publikasi |
| Verifikasi | tabel + panel bawah | stepper, ringkasan ekstraksi, ruang kerja tiga panel |
| Tipografi | font sistem, tombol huruf kapital | Inter / Plus Jakarta Sans / JetBrains Mono dibundel |

## 3. Data dashboard: asal setiap angka
- **Integritas sitasi**: `CountLatestResultsByStatusAsync`, yaitu hasil dari job **selesai terakhir per dokumen**. Verifikasi ulang tidak menggandakan hitungan (sebelumnya 4 job untuk 1 dokumen akan terhitung 4 kali).
- **Proyek, dokumen, job, perlu ditinjau, diduga fabrikasi, pencarian tersimpan**: app.db.
- **Aktivitas**: stempel waktu nyata (proyek dibuat, dokumen diimpor, job mulai/selesai, pencarian terakhir). Tidak ada tabel log baru.
- **AI Engine**: `/v1/health`, `/v1/system/hardware`, `/v1/system/process` (baru), `/v1/models`. Nilai yang gagal diambil ditulis "tidak tersedia".
- **Sumber akademik**: `/v1/providers` + `/v1/providers/requests`. Log permintaan hanya di memori engine, maks. 500, sejak engine dimulai, dan diberi label begitu.

## 4. Bagian brief yang tidak dibuat atau dibuat berbeda
| Permintaan | Keputusan | Alasan |
|---|---|---|
| KPI *Total Publications*, chart *Publication Trends* | tidak dibuat | hasil pencarian tidak disimpan; butuh fitur Pustaka referensi |
| KPI *Total Citations* | diganti "sitasi terverifikasi" | hanya sitasi yang diverifikasi yang tercatat |
| *Evidence Availability* | tidak dibuat | belum ada agregasi cakupan bukti; data tersedia di `result_json` |
| *View Research Analytics* | tidak dibuat | belum ada halaman analitik |
| AI Engine *View Logs* | tidak dibuat | belum ada penampil log engine |
| AI Engine *active jobs / progress* | tidak di kartu | job aktif tampil di angka "Job verifikasi … belum selesai" dan di halaman Verifikasi |
| *Hallucination Detection* | digabung ke Verifikasi sitasi | status *Diduga fabrikasi* adalah bagian verifikasi; tersedia sebagai filter status |
| Menu Author Profile, Reference Library, Evidence Explorer, Analytics, Research Lab | daftar "Direncanakan" tanpa tautan | belum ada fitur |
| MudDrawer / MudNavMenu / MudAppBar / MudChart | diganti shell dan grafik HTML/SVG sendiri | kontrol penuh atas status ringkas, warna status, aksesibilitas; MudBlazor tetap untuk input, menu, dialog, tabel, snackbar |
| Multi-sort MudDataGrid di hasil pencarian | diganti daftar baris + satu pilihan urutan | baris lebih mudah dibaca untuk metadata akademik; urutan tersedia: relevansi, tahun ↑/↓, sitasi per sumber |
| Filter jenis dokumen & open access | disaring setelah pengambilan, diberi label | `SearchQuery` engine belum mendukungnya |
| Kontrol jendela native | tidak diubah | shell berada di dalam WebView; bingkai jendela tetap milik sistem |

## 5. Pengujian
| Uji | Hasil |
|---|---|
| `build-dotnet-core` (Application, Infrastructure, Tests termasuk `DashboardTests` dan `CommandSearchTests` baru, integrasi engine termasuk `/v1/system/process`) | lulus di CI setiap tahap |
| `build-windows` (MAUI net10.0-windows) | lulus di CI setiap tahap |
| `build-macos`, `build-website` | dijalankan pada commit UI-6; lihat Actions branch `feat/ui-redesign` |
| Engine: `tests/test_security.py` (termasuk tes endpoint proses), ruff, mypy | lulus lokal |
| Cek kontras token (24 pasangan) | lulus (`build-tokens.mjs`) |
| Pratinjau CSS statis (Playwright + Chrome) 1100×800, 1280×720, 1366×768, 1440×900, 1920×1080; terang/gelap; sidebar ringkas | tidak ada overflow horizontal; satu perbaikan (kolom skor terlipat pada 1100 px) |

**Belum diuji, perlu Anda jalankan:**
- Aplikasi sungguhan di Windows (T470) dan macOS: tampilan nyata komponen MudBlazor, Ctrl/⌘ K, seret panel, pemilih file dari `?import=1`, status Connectivity.
- Pembaca layar (NVDA / VoiceOver).
- Skala tampilan Windows 125–150%.

Pratinjau statis hanya memeriksa CSS layout dengan markup tiruan, **bukan** tangkapan layar aplikasi.

## 6. Risiko dan keterbatasan
- `color-mix()` dan `:has()` butuh WebView2 ≥ 111 dan macOS 13+/Safari 16.2+. Keduanya tersedia di runtime yang didukung, tetapi belum diuji di mesin macOS lama.
- Status internet dari MAUI `Connectivity` menunjukkan akses jaringan menurut OS, bukan keberhasilan menghubungi API akademik.
- CPU engine adalah persen satu inti sejak pemeriksaan sebelumnya. Nilainya kosong sampai pemeriksaan kedua (±15 detik).
- Notifikasi hanya bertahan selama sesi aplikasi.

## 7. Menu tambahan (gelombang 1–2)

Permintaan lanjutan: sembilan menu yang sebelumnya ada di daftar "Direncanakan". Dikerjakan bertahap; daftar "Direncanakan" kini tinggal Dataset, Eksperimen, dan Evaluasi model & ablasi (gelombang 3, mode peneliti).

| Menu | Rute | Sumber data | Catatan |
|---|---|---|---|
| Evidence explorer | `/evidence` | Bukti di `result_json` hasil verifikasi terakhir tiap dokumen | Tidak memanggil jaringan; penyorotan istilah hanya visual |
| Analitik sitasi | `/analytics/citations` | Status hasil verifikasi terakhir per dokumen | Abstain tetap abu-abu |
| Laporan riset | `/reports` | Proyek aktif | HTML, CSV, DOCX. PDF lewat Cetak → Simpan sebagai PDF dari HTML |
| Pustaka referensi | `/library` | `library_items` (docs/07, migrasi v4) | Ditambah dari Pencarian, Profil penulis, atau impor berkas |
| Analitik bibliometrik | `/analytics/bibliometrics` | Pustaka proyek aktif | Sitasi dan h/g/i10 dari satu sumber pilihan; publikasi tanpa data di sumber itu dilaporkan, tidak diperkirakan |
| Profil penulis | `/authors` | OpenAlex, Semantic Scholar (lewat engine) | Kandidat digabung hanya bila ORCID sama; nama sama tidak digabung. Indikator per sumber, tidak dijumlahkan |

Keterbatasan:
- Scopus Author API butuh akses institusi dan belum dipakai; Google Scholar hanya tautan pencarian profil di browser.
- Pemakaian publikasi di dokumen dicocokkan dari hasil verifikasi terakhir lewat DOI, lalu judul ternormalisasi. Referensi tanpa DOI dengan judul berbeda ejaan tidak terhubung.
- Karya penulis dibatasi 200 per sumber. OpenAlex mengembalikan 200 dengan sitasi terbanyak; Semantic Scholar mengembalikan 200 pertama menurut urutannya sendiri. Bila terpotong, halaman menyebutkannya.
- Belum ada uji komponen UI otomatis untuk halaman baru; logika inti (dedup, ekspor, bibliometrik, pengelompokan ORCID) diuji di `LibraryTests` dan `AnalyticsTests`.

