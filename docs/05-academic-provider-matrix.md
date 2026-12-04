# 05 — Academic Provider Capability Matrix

> Status: Draft Phase 0 · Diverifikasi 2026-12-05. **Kategori PoP ≠ status akses API.** Kolom "Kategori referensi" mengikuti Master Prompt (berbasis Publish or Perish); kolom "Akses aktual" berdasarkan dokumentasi resmi provider.

## 1. Kategori vs Akses Aktual

| Provider | Kategori referensi (PoP-style) | Akses aktual (verifikasi) | Status default di CiteNalar | MVP |
|---|---|---|---|---|
| Crossref | A — Free | REST API publik; polite pool via `mailto`; Plus berbayar | Available | ✅ |
| Google Scholar | A — Free | **Tidak ada API publik resmi**; robots.txt men-disallow `/scholar` | **Manual Import Only** | ✅ (import) |
| Google Scholar Profile | A — Free | Sama seperti di atas | **Manual Import Only** | ✅ (import) |
| PubMed (E-utilities) | A — Free | Gratis; API key opsional (menaikkan batas) | Available | ✅ |
| OpenAlex | A — Free | **API key wajib sejak 13 Feb 2026**; usage-based pricing, free 1 USD/hari | Not Configured → Connected | ✅ |
| Scopus (Elsevier) | B — Free registration | API key gratis untuk non-commercial; data penuh butuh entitlement/subscription institusi (jaringan kampus atau institutional token) | Not Configured / Subscription Required | ⚠ (D5) |
| Semantic Scholar | B — Free registration | Tanpa key: pool bersama; dengan key: 1 RPS (intro) | Available / Connected | ✅ |
| Lens.org | C — Subscription | Interface extension saja | — | ❌ |
| Web of Science | C — Subscription | Interface extension saja | — | ❌ |
| External import | D | BibTeX, RIS, CSV, JSON (MVP); Excel, EndNote XML, PoP/Scopus/Zotero/Mendeley export (P) | Available | ✅ |

## 2. Capability Matrix

Legenda: ✅ didukung · ◐ terbatas · ❌ tidak · ❓ verifikasi saat Phase 2 · — tidak relevan

| Capability | Crossref | OpenAlex | PubMed | S2 | Scopus | GS (import) |
|---|---|---|---|---|---|---|
| Search publications | ✅ | ✅ | ✅ | ✅ | ✅ (subscriber views lebih lengkap) | ◐ manual |
| Search by DOI | ✅ | ✅ (batch ≤100 via filter) | ✅ (term `[doi]`) | ✅ | ✅ | ❌ |
| Search by title | ✅ (`query.bibliographic`) | ✅ | ✅ | ✅ | ✅ | ◐ |
| Search by author | ✅ (`query.author`) | ✅ | ✅ | ✅ | ✅ (Author Search) | ◐ |
| Keywords | ✅ | ✅ | ✅ | ✅ | ✅ | ◐ |
| Year filter | ✅ | ✅ | ✅ | ✅ | ✅ | ◐ |
| Metadata | ✅ | ✅ | ✅ | ✅ | ✅ | ◐ (dari file) |
| Abstract | ◐ (sebagian, JATS) | ◐ (inverted index) | ✅ | ◐ | ◐/✅ tergantung view | ❌ |
| Author info | ◐ | ✅ | ◐ | ✅ | ✅ | ◐ |
| Citations (cited-by) | ◐ (count) | ✅ | ◐ (via PMC/elink) | ✅ | ✅ (count) | ◐ (count dari file) |
| References | ◐ (bila didepositkan) | ✅ | ◐ | ✅ | ◐ | ❌ |
| Related publications | ❌ | ✅ | ✅ (elink) | ✅ (recommendations) | ❓ | ❌ |
| Full-text availability | ◐ (link) | ✅ (OA locations) | ✅ (PMC) | ✅ (openAccessPdf) | ◐ | ❌ |
| Open access status | ◐ | ✅ | ◐ | ✅ | ◐ | ❌ |
| Test connection | ✅ | ✅ (`/rate-limit`) | ✅ (`einfo`) | ✅ | ✅ | — |

Matrix ini adalah hipotesis kerja; setiap sel ❓/◐ diuji dengan *live API test* di Phase 2 (tidak cukup mock).

## 3. Batas Laju & Kuota (resmi, per 2026-12-05)

| Provider | Tanpa credential | Dengan credential | Konfigurasi CiteNalar (default konservatif) |
|---|---|---|---|
| Crossref | Public: single DOI 5 rps (konkurensi 1); list/query 1 rps (konkurensi 1) | Polite (`mailto`): DOI 10 rps (konk. 3); list/query 3 rps (konk. 3). Plus (berbayar): 150 rps | Polite: DOI 8 rps/konk. 2, query 2 rps/konk. 2 |
| OpenAlex | Basic queries; budget keyless ±10× lebih kecil; 10 rps (1 untuk heavy/semantic search) | Free key: 1 USD/hari; 30 rps (2 heavy search, 1 semantic). Singleton 0 USD, list/filter 0,0001 USD, search 0,001 USD per call | 10 rps; `per_page=100`; pakai singleton & DOI batch filter bila bisa; tampilkan sisa budget dari `/rate-limit` |
| PubMed E-utilities | 3 rps per IP | 10 rps per key (lebih tinggi atas permintaan) | 2,5 / 8 rps; parameter `tool` & `email` |
| Semantic Scholar | Pool bersama untuk semua pengguna tanpa key; bisa di-throttle | Intro 1 RPS semua endpoint | 0,9 rps dengan key; tanpa key: backoff agresif |
| Scopus | Key wajib | Kuota per API per minggu (mis. Search 20.000/minggu & 9 rps; Abstract Retrieval 10.000/minggu & 9 rps; Author Search 5.000/minggu & 2 rps); akses data perlu entitlement terverifikasi | 80% dari batas; baca header `X-RateLimit-*` |

## 4. Status Provider (state machine)

```
Not Configured ──(key valid)──▶ Connected ──(429)──▶ Rate Limited ──(cooldown)──▶ Connected
      │                             │
      │                         (401/403) ▶ Authentication Required / Subscription Required
      ▼
Available (tanpa key diperlukan)        Unavailable (timeout/5xx berulang → circuit open)
Manual Import Only (Google Scholar)
```

## 5. Pemetaan Error → Pesan Pengguna

| Kondisi | HTTP | Status | Pesan (ID) |
|---|---|---|---|
| Key salah | 401 | Authentication Required | "API key {provider} tidak valid. Periksa di Pengaturan > API Akademik." |
| Tidak berlangganan / di luar jaringan kampus (Scopus) | 401/403 | Subscription Required | "Akses Scopus penuh membutuhkan langganan institusi. Coba dari jaringan kampus atau tambahkan Institutional Token." |
| Query tidak valid | 400 | — | "Query tidak dapat diterjemahkan untuk {provider}: {detail}." |
| Tidak ditemukan | 404 | — | "Tidak ditemukan di {provider}" (bukan bukti fabrikasi) |
| Rate limit | 429 | Rate Limited | "Batas permintaan {provider} tercapai. Melanjutkan otomatis dalam {n} detik." |
| Budget OpenAlex habis | 429 ❓ | Rate Limited | "Kredit harian OpenAlex habis. Reset besok atau gunakan sumber lain." |
| Timeout / 5xx | — | Unavailable (sementara) | "{provider} tidak merespons. Hasil dari sumber lain tetap ditampilkan." |

## 6. Catatan Lisensi Data

- OpenAlex: data CC0; snapshot bulk gratis.
- Crossref: metadata umumnya terbuka; abstrak milik penerbit — tampilkan dengan atribusi, jangan redistribusi massal tanpa cek.
- Semantic Scholar: tunduk API License Agreement (dilarang mengakali rate limit; atribusi saat menampilkan data).
- Scopus: penggunaan non-commercial/akademik; jangan redistribusi data mentah dalam dataset publik.
- PubMed/PMC: full-text hanya dari PMC OA subset sesuai lisensi artikel.

## Referensi

- Crossref access & limits — https://crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/
- OpenAlex changelog (key wajib) — https://help.openalex.org/hc/en-us/articles/38868153578263-Changelog
- OpenAlex pricing & rate limits — https://help.openalex.org/api/authentication/ · https://help.openalex.org/access/pricing/
- NCBI E-utilities guidelines — https://www.ncbi.nlm.nih.gov/books/NBK25497/
- Semantic Scholar API — https://semanticscholar.org/product/api · tutorial https://webflow.semanticscholar.org/product/api/tutorial · license https://semanticscholar.org/product/api/license
- Elsevier API key settings — https://dev.elsevier.com/api_key_settings.html ; FAQ (subscriber/kampus) — https://nonprod-devportal.elsevier.com/support.html
- pybliometrics access notes — https://pybliometrics.readthedocs.io/en/stable/access.html
- Google Scholar SRR API (bukan Scholar API) — https://support.google.com/websearch/answer/16091809?hl=en
- PoP Google Scholar CAPTCHA handling — https://harzing.com/resources/publish-or-perish/tutorial/google-scholar/captchas
