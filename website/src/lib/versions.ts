// Riwayat versi untuk website: rilis yang benar-benar dipublikasikan di GitHub (dibaca saat build),
// dipadukan dengan catatan rilis di docs/release-notes. Tidak ada versi yang ditampilkan bila belum dirilis.
import { getCollection } from "astro:content";
import { marked } from "marked";
import type { Lang } from "../i18n/ui";
import { loadReleases } from "./releases.mjs";

export type VersionInfo = {
  tag: string;
  version: string;
  name: string;
  url: string;
  publishedAt: string | null;
  prerelease: boolean;
  latest: boolean;
  summary: string;
  html: string;
  installerDownloads: number;
};

/** Bagian catatan untuk bahasa yang diminta: Indonesia di atas "---", Inggris di bawahnya. */
export function notesFor(markdown: string, lang: Lang): string {
  const parts = markdown.split(/\r?\n---\r?\n/);
  const pick = lang === "en" && parts.length > 1 ? parts[parts.length - 1] : parts[0];
  return (pick ?? "").trim();
}

/** Ringkasan satu kalimat: paragraf pertama tanpa kalimat tebal pembuka ("**Pra-rilis CiteNalar x.**"). */
export function summaryOf(notes: string): string {
  const first = notes.split(/\r?\n\s*\r?\n/)[0] ?? "";
  const plain = first.replace(/^\*\*[^*]+\*\*\s*/, "").replace(/\*\*/g, "").replace(/`/g, "").trim();
  const m = plain.match(/^(.+?[.!?])(\s|$)/);
  let out = (m ? m[1] : plain).trim();
  if (out.length > 110) {
    const colon = out.indexOf(":");
    out = colon > 20 ? `${out.slice(0, colon)}.` : `${out.slice(0, 107).replace(/\s+\S*$/, "")}…`;
  }
  return out;
}

export async function loadVersions(lang: Lang): Promise<VersionInfo[]> {
  const data = await loadReleases();
  const files = await getCollection("releaseNotes");
  const byTag = new Map(files.map((e) => [(e.filePath ?? e.id).split(/[\\/]/).pop()!.replace(/\.md$/, ""), e.body ?? ""]));
  const latestTag = (data.releases.find((r) => !r.prerelease) ?? data.releases[0])?.tag;
  return data.releases.map((r) => {
    const raw = byTag.get(r.tag) ?? r.notes ?? "";
    const notes = notesFor(raw, lang);
    return {
      tag: r.tag,
      version: r.tag.replace(/^v/, ""),
      name: r.name,
      url: r.url,
      publishedAt: r.publishedAt,
      prerelease: r.prerelease,
      latest: r.tag === latestTag,
      summary: summaryOf(notes),
      html: notes ? (marked.parse(notes, { async: false }) as string) : "",
      installerDownloads: r.assets
        .filter((a) => a.kind === "windows" || a.kind === "macos")
        .reduce((n, a) => n + a.downloads, 0),
    };
  });
}
