// Memastikan setiap tautan internal di dist/ menunjuk ke halaman atau berkas yang benar-benar ada
// (FR-WEB: tidak ada tautan fiktif). Tautan eksternal tidak diperiksa di sini.
import { readdir, readFile, stat } from "node:fs/promises";
import { join, resolve } from "node:path";

const dist = resolve(process.argv[2] ?? "dist");
const files = [];
async function walk(d) {
  for (const e of await readdir(d, { withFileTypes: true })) {
    const p = join(d, e.name);
    if (e.isDirectory()) await walk(p);
    else if (e.name.endsWith(".html")) files.push(p);
  }
}
async function exists(p) {
  try { return (await stat(p)).isFile(); } catch { return false; }
}
async function target(href) {
  const path = decodeURIComponent(href.split("#")[0].split("?")[0]);
  const base = join(dist, path);
  return (await exists(base)) || (await exists(join(base, "index.html"))) || (await exists(`${base}.html`));
}
await walk(dist);
const broken = [];
let checked = 0;
for (const f of files) {
  const html = await readFile(f, "utf8");
  for (const m of html.matchAll(/\s(?:href|src)="(\/[^"]*)"/g)) {
    const href = m[1];
    if (href.startsWith("//")) continue;
    checked++;
    if (!(await target(href))) broken.push(`${f.slice(dist.length)} → ${href}`);
  }
}
console.log(`${files.length} halaman, ${checked} tautan internal diperiksa`);
if (broken.length) {
  console.error(`Tautan internal rusak (${broken.length}):\n` + broken.join("\n"));
  process.exit(1);
}
