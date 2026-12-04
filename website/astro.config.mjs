// @ts-check
import { defineConfig } from "astro/config";
import tailwindcss from "@tailwindcss/vite";

// Situs statis: tidak ada pemrosesan AI atau unggah dokumen di website (Master Prompt §9).
export default defineConfig({
  site: "https://citenalar.org",
  output: "static",
  trailingSlash: "ignore",
  i18n: {
    locales: ["id", "en"],
    defaultLocale: "id",
    routing: { prefixDefaultLocale: false },
  },
  vite: {
    plugins: [tailwindcss()],
  },
});
