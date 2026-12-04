# ADR-0006: Google Scholar & Google Scholar Profile = Manual Import Only

- Status: **Proposed** · Tanggal: 2026-12-05

## Konteks
Google tidak menyediakan API publik resmi untuk Scholar; Scholar meminta perangkat otomatis menghormati robots.txt (yang men-disallow path pencarian). Google SRR API adalah API Google Search, bukan Scholar, khusus riset non-komersial dengan persetujuan. Master Prompt melarang CAPTCHA bypass/proxy rotation.

## Keputusan
- Tidak ada pengambilan otomatis dari Scholar.
- Fitur: "Buka di Google Scholar" (browser default pengguna) + import BibTeX/EndNote/RIS/PoP export + import publikasi profil yang diekspor pengguna.
- Di UI, kategori referensi tetap "A — Free", status akses "Manual Import Only".
- Dalam evaluasi provider, Scholar tidak diperlakukan sebagai automated retrieval.

## Konsekuensi
+ Patuh ketentuan; tidak berisiko pemblokiran IP pengguna.
− Cakupan grey literature Scholar hanya lewat langkah manual pengguna.

## Alternatif ditolak
Library scraping (scholarly), layanan SERP pihak ketiga (SerpApi/Apify) — bergantung pada scraping dan ketentuan vendor.
