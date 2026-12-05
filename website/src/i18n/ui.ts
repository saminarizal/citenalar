export const languages = { id: "Bahasa Indonesia", en: "English" } as const;
export type Lang = keyof typeof languages;

export const REPO_URL = "https://github.com/saminarizal/citenalar";
export const ISSUES_URL = `${REPO_URL}/issues`;
export const RELEASES_URL = `${REPO_URL}/releases`;

export const ui = {
  id: {
    "meta.description":
      "CiteNalar — aplikasi desktop untuk menemukan literatur ilmiah, memverifikasi sitasi, dan memperkuat integritas riset dengan AI yang berjalan lokal.",
    "skip": "Lompat ke konten",
    "nav.label": "Navigasi utama",
    "nav.features": "Fitur",
    "nav.how": "Cara kerja",
    "nav.download": "Unduh",
    "nav.docs": "Dokumentasi",
    "nav.research": "Riset",
    "nav.faq": "FAQ",
    "nav.menu": "Menu",
    "theme.toggle": "Ganti tema terang/gelap",
    "lang.switch": "English",
    "footer.product": "Produk",
    "footer.project": "Proyek",
    "footer.legal": "Legal",
    "footer.license": "Perangkat lunak sumber terbuka berlisensi Apache-2.0. Website ini tidak memproses dokumen dan tidak memakai pelacak.",
    "link.installation": "Panduan instalasi",
    "link.requirements": "Kebutuhan sistem",
    "link.sources": "Sumber akademik",
    "link.changelog": "Catatan perubahan",
    "link.about": "Tentang",
    "link.contact": "Kontak",
    "link.privacy": "Privasi",
    "link.license": "Lisensi",
    "docs.title": "Dokumentasi",
    "docs.intro": "Panduan memakai CiteNalar, dari pemasangan sampai membaca hasil verifikasi.",
    "docs.back": "Semua dokumentasi",
    "docs.edit": "Sunting halaman ini di GitHub",
    "notfound.title": "Halaman tidak ditemukan",
    "notfound.body": "Alamat ini tidak ada di situs CiteNalar. Periksa ejaan alamatnya atau mulai dari beranda.",
    "notfound.home": "Ke beranda",
  },
  en: {
    "meta.description":
      "CiteNalar — a desktop app to discover scientific literature, verify citations, and strengthen research integrity with locally running AI.",
    "skip": "Skip to content",
    "nav.label": "Main navigation",
    "nav.features": "Features",
    "nav.how": "How it works",
    "nav.download": "Download",
    "nav.docs": "Docs",
    "nav.research": "Research",
    "nav.faq": "FAQ",
    "nav.menu": "Menu",
    "theme.toggle": "Toggle light/dark theme",
    "lang.switch": "Bahasa Indonesia",
    "footer.product": "Product",
    "footer.project": "Project",
    "footer.legal": "Legal",
    "footer.license": "Open-source software licensed under Apache-2.0. This website does not process documents and uses no trackers.",
    "link.installation": "Installation guide",
    "link.requirements": "System requirements",
    "link.sources": "Academic sources",
    "link.changelog": "Changelog",
    "link.about": "About",
    "link.contact": "Contact",
    "link.privacy": "Privacy",
    "link.license": "License",
    "docs.title": "Documentation",
    "docs.intro": "How to use CiteNalar, from installation to reading verification results.",
    "docs.back": "All documentation",
    "docs.edit": "Edit this page on GitHub",
    "notfound.title": "Page not found",
    "notfound.body": "This address does not exist on the CiteNalar site. Check the spelling or start from the home page.",
    "notfound.home": "Go to home page",
  },
} as const;

export type UiKey = keyof (typeof ui)["id"];

export function t(lang: Lang, key: UiKey): string {
  return ui[lang][key];
}

/** Path situs untuk bahasa tertentu; `path` tanpa prefiks bahasa, diawali "/". */
export function localePath(lang: Lang, path = "/"): string {
  const clean = path === "/" ? "/" : `/${path.replace(/^\/+|\/+$/g, "")}/`;
  return lang === "id" ? clean : clean === "/" ? "/en/" : `/en${clean}`;
}

/** Path tanpa prefiks bahasa dari URL halaman saat ini. */
export function stripLocale(pathname: string): string {
  const p = pathname.replace(/^\/en(\/|$)/, "/");
  return p || "/";
}
