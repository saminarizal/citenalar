# ADR-0005: API lokal loopback-only dengan token sesi acak

- Status: **Accepted (sesuai Master Prompt §36)** · Tanggal: 2026-12-05

## Keputusan
Engine bind `127.0.0.1` pada port dinamis; token 256-bit dibuat per sesi dan diserahkan ke Desktop via stdout handshake; semua request wajib `Authorization: Bearer`; validasi header `Host`; CORS mati; watchdog parent PID.

## Konsekuensi
+ Proses lain/browser tidak bisa memakai engine tanpa token; mitigasi DNS rebinding.
− Debugging manual perlu membaca token dari log debug (hanya di build Debug).
