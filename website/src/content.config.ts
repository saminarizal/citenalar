import { defineCollection } from "astro:content";
import { glob } from "astro/loaders";
import { z } from "astro/zod";

// Halaman teks panjang: src/content/pages/<lang>/<slug>.md
const pages = defineCollection({
  loader: glob({ pattern: "**/*.md", base: "./src/content/pages" }),
  schema: z.object({ title: z.string(), description: z.string() }),
});

// Dokumentasi pengguna: src/content/docs/<lang>/<slug>.md
const docs = defineCollection({
  loader: glob({ pattern: "**/*.md", base: "./src/content/docs" }),
  schema: z.object({ title: z.string(), description: z.string(), order: z.number() }),
});

// Satu sumber kebenaran untuk catatan perubahan: CHANGELOG.md di akar repo
const changelog = defineCollection({
  loader: glob({ pattern: "CHANGELOG.md", base: ".." }),
});

export const collections = { pages, docs, changelog };
