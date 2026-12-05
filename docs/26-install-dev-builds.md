# 26 — Memasang Build Pengembangan (belum ditandatangani)

> Untuk penguji internal (Anda, pembimbing). Build ini **belum ditandatangani**, jadi Windows dan macOS akan memperingatkan saat dibuka. Jangan sebarkan ke publik (docs/19: rilis publik butuh persetujuan).

## Mengunduh
GitHub → Actions → **package-windows** atau **package-macos** → buka run terakhir yang sukses → bagian *Artifacts*:
- `citenalar-win-x64-dev-unsigned` → `CiteNalar-win-x64.exe`
- `citenalar-macos-arm64-dev-adhoc` → `CiteNalar-macos-arm64.dmg`

Artifact disimpan 14 hari. Setiap ZIP berisi `SHA256SUMS.txt`; cocokkan sebelum memasang:
- Windows (PowerShell): `Get-FileHash .\CiteNalar-win-x64.exe -Algorithm SHA256`
- macOS: `shasum -a 256 CiteNalar-macos-arm64.dmg`

## Windows 10/11 x64 (mis. ThinkPad T470)
1. Jalankan `CiteNalar-win-x64.exe`. SmartScreen akan menampilkan "Windows protected your PC". Pilih **More info → Run anyway**. Peringatan ini muncul karena installer belum ditandatangani (D3).
2. Pilih tipe **Lengkap** (dengan komponen AI lokal, ±1 GB setelah terpasang) atau **Ringkas** (verifikasi metadata saja).
3. Aplikasi terpasang per-pengguna di `%LOCALAPPDATA%\Programs\CiteNalar`, tanpa hak admin.
4. Data pengguna (proyek, app.db, engine.db, model) disimpan di folder AppData, terpisah dari folder instalasi. Data ini **tidak** terhapus saat uninstall. Kunci API ada di Windows Credential Locker.
5. Bila tampilan kosong, pasang *Microsoft Edge WebView2 Runtime* (Windows 11 biasanya sudah memilikinya).

## macOS 14+ Apple Silicon
1. Buka DMG, lalu seret **CiteNalar** ke **Applications**.
2. Gatekeeper akan menolak membukanya karena aplikasi belum dinotarisasi (D3/D4). Buka dengan klik kanan → **Open** → **Open**. Bila tetap diblokir, buka System Settings → Privacy & Security → **Open Anyway**. Alternatif lewat Terminal: `xattr -dr com.apple.quarantine /Applications/CiteNalar.app`.
3. Mac Intel tidak didukung (ADR-0008).

## Yang perlu dicek dan dilaporkan
- Dashboard: status AI Engine menjadi "berjalan" tanpa konfigurasi apa pun.
- Model AI: tidak muncul pesan "Paket ML … belum terpasang" (bila memilih tipe Lengkap); unduh kedua model, lalu cek integritas.
- Verifikasi: impor satu PDF → jalankan M1, lalu M7.
- Catat waktu mulai engine, waktu verifikasi, pemakaian RAM (Task Manager / Activity Monitor), dan pesan galat (salin teksnya).
