# ADR-0003: Kepemilikan database — dua file SQLite, satu penulis per file

- Status: **Proposed** · Tanggal: 2026-12-05

## Konteks
Master Prompt §6.4 meminta penetapan kepemilikan DB antara .NET dan Python untuk mencegah konflik tulis.

## Keputusan
- `app.db` — ditulis hanya oleh .NET (EF Core). State aplikasi & hasil final.
- `engine.db` + indeks FAISS — ditulis hanya oleh Python. Cache, artefak antara, eksperimen.
- Pertukaran data hanya via API lokal; tidak ada proses yang membuka DB milik proses lain untuk menulis.

## Konsekuensi
+ Tidak ada lock contention lintas proses; migrasi independen.
+ Engine dapat dipakai headless untuk Lab.
− Duplikasi sebagian data (hasil final disalin ke app.db) — diterima demi kejelasan kepemilikan.
− Backup harus mencakup kedua file + FAISS + files/.
