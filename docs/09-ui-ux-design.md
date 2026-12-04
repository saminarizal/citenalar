# 09 — UI/UX Specification (Desktop)

> Status: Draft Phase 0 · Komponen: MudBlazor 9.x · Token desain: 10-design-system.md

## 1. Prinsip
1. **Bukti dulu, label kemudian** — status verifikasi selalu bisa diklik untuk melihat evidence, skor, model, dan sumber.
2. **Jujur terhadap ketidakpastian** — status Unverified/Insufficient Evidence tampil netral (bukan merah).
3. **Transparansi jaringan** — setiap aksi online menunjukkan provider dan data yang dikirim.
4. **Minimal & akademik** — kepadatan informasi tinggi tapi hierarki jelas; tanpa dekorasi.

## 2. Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Header: logo · project switcher · global search · lang ID/EN · theme     │
├────────┬─────────────────────────────────────────────┬───────────────────┤
│ Side   │ Main content                                │ Detail panel      │
│ nav    │ (grid/list/editor)                          │ (evidence/        │
│        │                                             │  publication/doc) │
├────────┴─────────────────────────────────────────────┴───────────────────┤
│ Status bar: ● Internet · ● AI Engine (model, device) · Providers 4/6 · Jobs│
└──────────────────────────────────────────────────────────────────────────┘
```

Detail panel = `MudDrawer` kanan (resizable). Sidebar dapat diciutkan menjadi ikon.

## 3. Navigasi (dikelompokkan)

| Grup | Halaman |
|---|---|
| Overview | Dashboard |
| Discover | Academic Search · Author Profile Search · Search History · Reference Recommendation |
| Workspace | Research Workspace · Document Management · Reference Management |
| Verify | Citation Extraction · Citation Verification · Semantic Analysis · Evidence Explorer · Hallucination Detection · Verification Reports |
| Analyze | Bibliometric Analytics |
| Research | Experiment Lab |
| System | AI Model Management · Academic API Settings · Application Settings · Activity Logs · Help · About |

MVP menyembunyikan halaman P/F di balik flag (tidak ada tombol tanpa fungsi — Master Prompt §44).

## 4. Spesifikasi Halaman Kunci

### 4.1 Dashboard
- Kartu: projects, documents, references, searches; status verifikasi (8 status) sebagai stacked bar; provider status; AI engine (model, CPU/RAM, job aktif).
- **Empty state** produksi: "Belum ada data. Mulai dengan Pencarian atau Impor dokumen." (tanpa angka fiktif).

### 4.2 Academic Search
- Form: mode tab (Simple / Advanced / DOI / Author / Import). Advanced menampilkan builder AND/OR/NOT dan pratinjau *translated query* per provider (`/v1/search/translate`).
- Pemilih provider dengan chip status (warna + ikon + teks, bukan warna saja).
- Progress per provider (MudProgressLinear) + tombol Cancel.
- Hasil: `MudDataGrid` virtualized; kolom default: Title, Authors, Year, Venue, DOI, Citations (popover per provider), Sources, OA, Metadata status. Column chooser menyimpan preferensi.
- Banner partial: "Semantic Scholar gagal (rate limited). Menampilkan hasil 3 dari 4 sumber."
- Panel "Data terkirim": daftar request (provider, endpoint, parameter tanpa key).

### 4.3 Citation Verification
- Langkah (MudStepper): 1) Pilih dokumen/ref list → 2) Tinjau ekstraksi (edit mapping sitasi↔referensi) → 3) Konfigurasi (provider, scope evidence, model, consent) → 4) Jalankan → 5) Hasil.
- Hasil: tabel klaim × status; filter per status; klik baris → Evidence panel.

### 4.4 Evidence Explorer (detail panel)
Urutan sesuai Master Prompt §23 Stage 8: klaim asli → sitasi asli → metadata (cited vs found, diff per field) → hasil verifikasi metadata → skor similarity (dengan catatan "bukan bukti kebenaran") → evidence top-k (sorot kalimat, lokasi, skor BM25/dense/RRF) → NLI probs → confidence (+ "belum dikalibrasi" bila relevan) → status final → penjelasan → URL sumber → timestamp → versi model.

### 4.5 Academic API Settings
Per provider: kategori referensi (badge A/B/C/D) **terpisah** dari status akses aktual; enable toggle; field key (masked, tombol show); insttoken; email kontak; timeout; max results; rps; cache TTL; Test Connection; last success; last error. Tautan "Cara mendapatkan API key".

### 4.6 AI Model Management
Kartu model: nama, versi (revision), ukuran, lisensi, kompatibilitas (CPU/CUDA/MPS), status, progress unduh, tombol Hapus (konfirmasi).

## 5. Status Visual Verifikasi

| Status | Ikon | Warna token | Makna singkat |
|---|---|---|---|
| Supported | check-circle | `status.supported` (Trust Green) | Bukti mendukung |
| Unsupported | minus-circle | `status.unsupported` (amber) | Bukti ditemukan tapi tidak mendukung |
| Contradictory | x-octagon | `status.contradictory` (merah) | Bukti bertentangan |
| Invalid Metadata | tag-alert | `status.metadata` (oranye) | Publikasi ada, metadata salah |
| Irrelevant Citation | link-off | `status.irrelevant` (ungu keabu) | Publikasi tidak relevan dengan klaim |
| Suspected Fabricated | alert-triangle | `status.fabricated` (merah tua) | ≥2 indikator fabrikasi |
| Unverified | help-circle | `status.neutral` (slate) | Tidak dapat diverifikasi (mis. offline/provider gagal) |
| Insufficient Evidence | file-question | `status.neutral` (slate) | Publikasi ada, bukti tidak cukup |

Selalu ikon + teks + warna (aksesibilitas).

## 6. State Patterns
Loading (skeleton), Empty (ilustrasi ringan + CTA), Error (pesan i18n + aksi pemulihan + detail teknis lipat), Offline (banner + fitur online dinonaktifkan dengan tooltip), Progress (job tray di status bar), Confirmation dialog untuk hapus/kirim data eksternal/overwrite.

## 7. Aksesibilitas & Keyboard
- Target WCAG 2.1 AA; kontras teks ≥ 4.5:1 (diverifikasi untuk palet di 10).
- Shortcut: `Ctrl/⌘+K` command palette, `Ctrl/⌘+F` cari di grid, `Ctrl/⌘+Enter` jalankan, `Esc` tutup panel.
- Fokus terlihat; urutan tab logis; label ARIA pada ikon.

## 8. i18n
Semua string di `.resx` (`Strings.id.resx`, `Strings.en.resx`); format angka/tanggal sesuai locale; istilah teknis tetap Inggris bila lazim (DOI, NLI, h-index).
