export const languages = { id: "Bahasa Indonesia", en: "English" } as const;
export type Lang = keyof typeof languages;

export const ui = {
  id: {
    "meta.description":
      "CiteNalar — aplikasi desktop untuk menemukan literatur ilmiah, memverifikasi sitasi, dan memperkuat integritas riset dengan AI yang berjalan lokal.",
    "nav.features": "Fitur",
    "nav.how": "Cara Kerja",
    "nav.download": "Unduh",
    "nav.docs": "Dokumentasi",
    "hero.tagline": "Verify. Discover. Trust.",
    "hero.description":
      "Temukan literatur ilmiah, verifikasi sitasi, dan perkuat integritas riset dengan kecerdasan buatan — dokumen Anda tetap di komputer Anda.",
    "hero.status": "Dalam pengembangan. Belum ada installer yang dirilis.",
    "hero.cta.primary": "Pantau rilis di GitHub",
    "hero.cta.secondary": "Lihat rencana fitur",
    "theme.toggle": "Ganti tema terang/gelap",
    "footer.license": "Perangkat lunak sumber terbuka berlisensi Apache-2.0.",
    "lang.switch": "English",
  },
  en: {
    "meta.description":
      "CiteNalar — a desktop app to discover scientific literature, verify citations, and strengthen research integrity with locally running AI.",
    "nav.features": "Features",
    "nav.how": "How It Works",
    "nav.download": "Download",
    "nav.docs": "Documentation",
    "hero.tagline": "Verify. Discover. Trust.",
    "hero.description":
      "Discover scientific literature, verify citations, and strengthen research integrity through artificial intelligence — your documents stay on your computer.",
    "hero.status": "In development. No installer has been released yet.",
    "hero.cta.primary": "Follow releases on GitHub",
    "hero.cta.secondary": "See planned features",
    "theme.toggle": "Toggle light/dark theme",
    "footer.license": "Open-source software licensed under Apache-2.0.",
    "lang.switch": "Bahasa Indonesia",
  },
} as const;

export type UiKey = keyof (typeof ui)["id"];

export function t(lang: Lang, key: UiKey): string {
  return ui[lang][key];
}

export const REPO_URL = "https://github.com/saminarizal/citenalar";
