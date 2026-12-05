// Status akses berdasarkan dokumentasi resmi tiap penyedia (docs/05, diverifikasi 2026-12-05)
// dan uji koneksi nyata di CI (live-providers). Kategori ≠ status akses.
export type Access = "api" | "api-key" | "entitlement" | "manual";

export const PROVIDERS: {
  name: string;
  access: Access;
  key: { id: string; en: string };
  note: { id: string; en: string };
  docs: string;
}[] = [
  {
    name: "Crossref",
    access: "api",
    key: { id: "Tidak perlu. Isi email kontak agar masuk polite pool.", en: "Not needed. Add a contact email to use the polite pool." },
    note: { id: "Metadata DOI terdaftar; abstrak hanya bila didepositkan penerbit.", en: "Registered DOI metadata; abstracts only when deposited by the publisher." },
    docs: "https://crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/",
  },
  {
    name: "OpenAlex",
    access: "api-key",
    key: { id: "Wajib (gratis, dengan kuota harian).", en: "Required (free, with a daily allowance)." },
    note: { id: "Cakupan luas lintas disiplin; abstrak sebagai inverted index.", en: "Broad cross-disciplinary coverage; abstracts as an inverted index." },
    docs: "https://help.openalex.org/api/authentication/",
  },
  {
    name: "Semantic Scholar",
    access: "api",
    key: { id: "Opsional. Tanpa key memakai kuota bersama; dengan key 1 permintaan/detik.", en: "Optional. Without a key you share a common pool; with a key, 1 request/second." },
    note: { id: "Kuat untuk ilmu komputer dan biomedis.", en: "Strong for computer science and biomedicine." },
    docs: "https://www.semanticscholar.org/product/api",
  },
  {
    name: "PubMed",
    access: "api",
    key: { id: "Opsional (NCBI API key menaikkan batas).", en: "Optional (an NCBI API key raises the limit)." },
    note: { id: "Khusus biomedis dan ilmu hayati.", en: "Biomedicine and life sciences only." },
    docs: "https://www.ncbi.nlm.nih.gov/books/NBK25497/",
  },
  {
    name: "Scopus (Elsevier)",
    access: "entitlement",
    key: { id: "Wajib: API key Elsevier. Data lengkap butuh langganan institusi.", en: "Required: an Elsevier API key. Full data needs an institutional subscription." },
    note: { id: "Hasil tergantung hak akses institusi Anda.", en: "Results depend on your institution's entitlement." },
    docs: "https://dev.elsevier.com/api_key_settings.html",
  },
  {
    name: "Google Scholar",
    access: "manual",
    key: { id: "Tidak ada API publik resmi.", en: "No official public API." },
    note: { id: "Tidak pernah dicari otomatis. Impor berkas ekspor (BibTeX/RIS/CSV/JSON) sudah didukung AI Engine; layar impornya di aplikasi belum tersedia.", en: "Never searched automatically. Importing exported files (BibTeX/RIS/CSV/JSON) is supported by the AI Engine; the import screen in the app is not available yet." },
    docs: "https://support.google.com/websearch/answer/16091809?hl=en",
  },
];
