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

// Catatan rilis per versi: docs/release-notes/v<versi>.md (sama dengan teks rilis GitHub).
// Bagian Indonesia di atas garis "---", ringkasan Inggris di bawahnya.
const releaseNotes = defineCollection({
  loader: glob({ pattern: "v*.md", base: "../docs/release-notes" }),
});

export const collections = { pages, docs, changelog, releaseNotes };
