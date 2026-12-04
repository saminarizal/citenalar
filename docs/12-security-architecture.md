# 12 — Security Architecture

> Status: Draft Phase 0 · Model ancaman: STRIDE ringkas · Prinsip: local-first, least data egress, untrusted input

## 1. Aset
| Aset | Sensitivitas |
|---|---|
| Dokumen riset pengguna (naskah belum terbit) | Tinggi |
| API key / institutional token provider | Tinggi |
| Hasil verifikasi & catatan | Sedang |
| Model & runtime AI yang diunduh | Integritas tinggi (supply chain) |
| Installer & update | Integritas tinggi |

## 2. Trust Boundaries
1. Desktop ↔ AI Engine (loopback) — proses lain di mesin yang sama adalah pihak tak dipercaya.
2. Engine ↔ Provider (internet) — respons provider = data tak dipercaya.
3. App ↔ GitHub Releases / Hugging Face (unduhan) — integritas harus diverifikasi.
4. Dokumen pengguna — konten tak dipercaya (PDF berbahaya, prompt injection).

## 3. STRIDE

| Ancaman | Contoh | Kontrol |
|---|---|---|
| Spoofing | Proses lokal lain memanggil API engine | Bind 127.0.0.1 saja; token bearer 256-bit acak per sesi; tolak `Origin`/`Host` asing (anti DNS-rebinding); port dinamis |
| Tampering | Model/runtime/installer dimodifikasi | SHA-256 dipin di manifest bertanda tangan; code signing; verifikasi signature sebelum eksekusi update |
| Repudiation | Tidak jelas data apa dikirim keluar | `audit_logs` mencatat setiap request provider (tanpa secret) |
| Information disclosure | API key bocor di log/DB; dokumen terkirim | Secure storage OS; redaksi log; consent per aksi untuk full-text keluar; tidak ada telemetry default |
| Denial of service | PDF bom/zip bom; dokumen sangat besar | Batas ukuran & halaman; timeout parser; parsing di subprocess dengan batas memori |
| Elevation of privilege | Path traversal via nama file; eksekusi kode dari dokumen | Normalisasi path & whitelist direktori data; tidak mengeksekusi makro/JS dokumen; deserialisasi aman (safetensors, bukan pickle) |

## 4. Kontrol Rinci

### 4.1 Credential
- Windows & macOS: `Microsoft.Maui.Storage.SecureStorage` (Windows: data protection terenkripsi per pengguna; macOS/Mac Catalyst: Keychain — perlu entitlement keychain-access-groups yang benar; uji di Phase 5).
- DB menyimpan `secret_ref` saja. Engine menerima key di memori via API; tidak ditulis ke disk.
- Redaksi otomatis pola key/token di semua log (.NET & Python).

### 4.2 Local API
- `uvicorn --host 127.0.0.1 --port 0` (port acak) ; token dicek di middleware sebelum routing; CORS dinonaktifkan; cek header `Host` ∈ {`127.0.0.1:<port>`}.
- Engine mati otomatis bila parent PID hilang (watchdog).

### 4.3 Input & File
- Validasi Pydantic untuk semua body; batas panjang string.
- File: cek magic bytes vs ekstensi; batas default 100 MB/1.000 halaman (dapat dikonfigurasi); path harus di bawah data dir (resolve + prefix check).
- SQL: EF Core parameterized; Python `sqlite3` parameter binding — tidak ada string concatenation.
- Model: hanya `safetensors`; tolak file `pickle`/`.bin` kecuali whitelist checksum.

### 4.4 Prompt Injection (untuk mode RAG generatif/LLM)
- Teks dokumen & evidence dibungkus sebagai data dengan delimiter; system prompt melarang mengikuti instruksi dalam evidence.
- Output generatif diverifikasi pasca-proses: setiap DOI/judul yang disebut harus ada di evidence set; jika tidak → dibuang (anti-referensi fiktif).
- Keputusan status **tidak pernah** diambil dari LLM generatif di mode default (decision engine deterministik).

### 4.5 Supply Chain
- Lockfile: `packages.lock.json` (.NET), `uv.lock` (Python), `package-lock.json`/`pnpm-lock.yaml` (website).
- Dependabot + `dotnet list package --vulnerable` + `pip-audit` + `npm audit` di CI.
- GitHub Actions dipin ke commit SHA; permission minimal; secret signing hanya di job release.
- SBOM (CycloneDX) dilampirkan pada rilis.

### 4.6 Update & Distribusi
- Update hanya dari GitHub Releases repositori resmi; manifest `release.json` berisi versi, URL aset, SHA-256, signature (minisign/sigstore — dipilih Phase 7).
- Tidak menjalankan installer yang gagal verifikasi; rollback via backup DB.

### 4.7 Privasi
- Tidak ada akun, tidak ada telemetry default. Bila kelak ada crash report: opt-in eksplisit, isi dapat ditinjau sebelum kirim.
- Panel transparansi menampilkan query/metadata yang dikirim per provider.
- Fitur "Hapus semua data" (dokumen, cache, vektor, log, credential).

## 5. Pengujian Keamanan
- Unit test middleware token/host; fuzzing parser (PDF/DOCX/BibTeX/RIS); path traversal test; uji redaksi log; SAST (CodeQL untuk C#, Python, TS); uji notarization/hardened runtime macOS.
