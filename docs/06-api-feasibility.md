# 06 — API Feasibility Report

> Status: Draft Phase 0 · Tanggal verifikasi: 2026-12-05
> Kesimpulan per provider: **GO**, **GO-CONDITIONAL**, atau **NO-GO (automated)**.

## Ringkasan Keputusan

| Provider | Keputusan | Syarat |
|---|---|---|
| Crossref | **GO** | Polite pool (`mailto` dari pengaturan pengguna atau email proyek); patuhi batas baru (berlaku sejak 1 Des 2025) |
| OpenAlex | **GO** | Pengguna membuat API key gratis sendiri; UI menampilkan sisa budget harian |
| PubMed / PMC | **GO** | `tool=CiteNalar`, `email`, API key opsional; full-text hanya PMC OA |
| Semantic Scholar | **GO** | Key opsional tetapi direkomendasikan; 1 RPS |
| Scopus | **GO-CONDITIONAL** | Key + entitlement; fitur subscriber hanya dari jaringan kampus/insttoken; hanya non-commercial |
| Google Scholar | **NO-GO (automated)** | Manual/browser-assisted + import file |
| Google Scholar Profile | **NO-GO (automated)** | Import file publikasi dari profil (ekspor pengguna) |
| Lens / WoS | Ditunda | Interface saja |

---

## 1. Crossref REST API
- **Base:** `https://api.crossref.org/works` ; DOI: `/works/{doi}`
- **Auth/pool:** Public (anonim), Polite (`mailto=` atau header agent), Plus (header `crossref-api-key: Bearer …`, berbayar).
- **Batas (resmi):** Public DOI 5 rps/konk. 1, query 1 rps/konk. 1; Polite DOI 10 rps/konk. 3, query 3 rps/konk. 3; Plus 150 rps.
- **Endpoint yang dipakai:** `query.bibliographic` (matching referensi bebas), `query.author`, `filter=from-pub-date,until-pub-date,type`, `select=` untuk ringkas, `rows`, cursor deep paging.
- **Risiko:** abstrak tidak selalu ada; metadata penerbit bervariasi; skor relevansi Crossref bukan probabilitas kecocokan → CiteNalar menghitung skor kecocokan sendiri (title similarity, author overlap, year delta).
- **Uji live Phase 2:** 100 DOI acak + 100 string referensi bebas; ukur hit-rate & latensi.

## 2. OpenAlex API
- **Base:** `https://api.openalex.org` ; entitas works/authors/sources/institutions/topics.
- **Auth:** `api_key=` wajib untuk penggunaan produksi sejak 13 Feb 2026 (tanpa key hanya untuk demo).
- **Biaya:** usage-based; free key 1 USD/hari; singleton 0, list/filter 0,0001 USD, search 0,001 USD per call; rate 30 rps (heavy search 2 rps).
- **Optimasi:** DOI batch `filter=doi:a|b|c` (≤100), `per_page=100`, `select=` field minimal, cache di `engine.db` dengan TTL.
- **Risiko:** perubahan harga/kuota di masa depan; abstrak berupa inverted index (perlu rekonstruksi); model pembiayaan bisa mempengaruhi eksperimen skala besar → untuk dataset tesis pertimbangkan **snapshot CC0** (gratis, bulk) daripada API.
- **Uji live:** `GET /rate-limit` untuk Test Connection.

## 3. PubMed E-utilities (+ PMC)
- **Base:** `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/` — `esearch`, `esummary`, `efetch`, `elink`, `einfo`.
- **Batas:** tanpa key >3 rps → error; dengan key 10 rps default. Pekerjaan besar disarankan di akhir pekan atau 21.00–05.00 ET.
- **Wajib:** parameter `tool` dan `email`.
- **Full-text legal:** PMC Open Access subset (lisensi per artikel dicatat).
- **Risiko:** cakupan biomedis saja → evaluasi provider harus memperhitungkan bias domain (Master Prompt §33).

## 4. Semantic Scholar Academic Graph API
- **Base:** `https://api.semanticscholar.org/graph/v1/` (+ recommendations API).
- **Batas:** tanpa key: pool bersama seluruh pengguna anonim (dapat di-throttle saat padat); dengan key: intro 1 RPS di semua endpoint (dapat dinaikkan setelah review).
- **Endpoint:** `paper/search`, `paper/{id}` (DOI:, PMID:, CorpusId:), `paper/batch` (POST), `author/search`, `paper/{id}/citations|references`.
- **Lisensi:** API License Agreement — dilarang mengakali rate limit; atribusi saat menampilkan data publik.
- **Risiko:** abstrak tidak selalu tersedia; 1 RPS membuat verifikasi besar lambat → gunakan `paper/batch` dan cache.

## 5. Scopus (Elsevier APIs)
- **Registrasi:** API key via dev.elsevier.com; gratis untuk non-commercial (akademik/sektor publik), tunduk kebijakan Elsevier.
- **Entitlement:** key baru tidak mendapat akses data sampai entitlement diverifikasi; fitur subscriber dianggap aktif hanya bila panggilan datang dari jaringan institusi pelanggan (atau `X-ELS-Insttoken`).
- **Kuota contoh (default key settings):** Scopus Search 20.000/minggu, 9 rps; Abstract Retrieval 10.000/minggu, 9 rps; Author Search 5.000/minggu, 2 rps; Author Retrieval 5.000/minggu, 3 rps; Affiliation Search 5.000/minggu, 6 rps; Serial Title 20.000/minggu, 6 rps. Kuota reset mingguan.
- **Non-subscriber:** akses terbatas (mis. AbstractRetrieval `view=META`, ScopusSearch dengan field lebih sedikit — menurut dokumentasi pybliometrics).
- **Header:** `X-ELS-APIKey`, `X-ELS-Insttoken` (opsional), `Accept: application/json`.
- **Error handling wajib:** 400, 401, 403, 404, 429, timeout, subscription restriction.
- **Risiko:** pengguna di luar jaringan kampus mendapat 401/403 → pesan jelas; jangan menyimpan insttoken di plaintext.
- **Keputusan dibutuhkan (D5):** apakah kampus Anda berlangganan Scopus *dan* API-nya.

## 6. Google Scholar & Google Scholar Profile
- **Fakta:** Google tidak menyediakan API publik resmi untuk Scholar. Google Search Researcher Result (SRR) API adalah API **Google Search** (bukan Scholar), hanya untuk riset non-komersial dengan aplikasi & persetujuan, kuota 1.000 query/hari per proyek.
- **Kebijakan CiteNalar:** tidak ada scraping, CAPTCHA bypass, atau proxy rotation (Master Prompt §15.2).
- **Integrasi sah yang dipilih:**
  1. **Browser-assisted:** tombol "Buka di Google Scholar" membangun URL pencarian dan membukanya di browser default pengguna (pengguna sendiri yang menjelajah).
  2. **Manual import:** pengguna mengekspor sitasi (Scholar menyediakan BibTeX/EndNote/RefMan/RefWorks) atau file Publish or Perish → import ke CiteNalar.
  3. **Profile:** pengguna mengekspor daftar publikasi dari profilnya → import.
- **Status:** "Manual Import Only". Tidak dihitung sebagai automated retrieval dalam evaluasi provider (Master Prompt §33).
- **Opsi yang ditolak:** layanan SERP pihak ketiga (SerpApi/Apify dll.) — bergantung pada scraping & ketentuan vendor; bila ingin dipertimbangkan, butuh keputusan eksplisit + kajian legal.

## 7. Model Download (Hugging Face Hub)
- Unduh dengan revisi terpin (commit hash) + verifikasi SHA-256; mirror opsional di GitHub Releases bila lisensi model mengizinkan redistribusi.

## 8. Rencana Uji Live (Phase 2)

| Uji | Provider | Kriteria lulus |
|---|---|---|
| Connection test | semua | status benar untuk key valid/invalid/kosong |
| DOI resolve 100 sampel | Crossref, OpenAlex, S2, (Scopus) | hit-rate & latensi tercatat; tidak ada 429 tak tertangani |
| Free-text reference match 100 sampel | Crossref, OpenAlex, S2 | Top-1 match precision tercatat |
| Rate-limit stress (terkendali) | masing-masing | limiter mencegah 429; bila 429 → backoff benar |
| Provider failure injection | mock + live timeout | partial results tampil |

> Catatan: hasil mock **tidak** boleh dilaporkan sebagai bukti integrasi berhasil.

## Referensi
Lihat daftar di 05-academic-provider-matrix.md, ditambah:
- Crossref rate limit announcement — https://crossref.org/blog/announcing-changes-to-rest-api-rate-limits/
- OpenAlex blog (usage-based pricing) — https://blog.openalex.org/?p=3953
- Elsevier developer portal — https://dev.elsevier.com
