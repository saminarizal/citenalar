// Data Download Center (FR-WEB-02/03): dibaca dari GitHub Releases API SAAT BUILD.
// Hanya rilis yang benar-benar ada (bukan draft) dan aset yang benar-benar terunggah yang ditampilkan.
// Hash SHA-256 diambil dari aset SHA256SUMS.txt pada rilis yang sama — tidak pernah dihitung atau ditebak.

const REPO = "saminarizal/citenalar";

/** @typedef {"windows" | "macos" | "ai" | "checksums" | "other"} AssetKind */
/**
 * @typedef {{ name: string, size: number, url: string, kind: AssetKind, offline: boolean, platform: "windows" | "macos" | null, sha256: string | null, downloads: number }} Asset
 * @typedef {{ tag: string, name: string, url: string, publishedAt: string | null, prerelease: boolean, notes: string, assets: Asset[] }} Release
 * @typedef {{ releases: Release[], error: string | null, fetchedAt: string, source: string }} ReleaseData
 */

/** @param {string} name @returns {AssetKind} */
export function assetKind(name) {
  const n = name.toLowerCase();
  if (n === "sha256sums.txt") return "checksums";
  if (/^citenalar-ml-.*\.tar\.br$/.test(n)) return "ai";
  if (/win-x64.*\.(exe|msix)$/.test(n)) return "windows";
  if (/macos-arm64.*\.dmg$/.test(n)) return "macos";
  return "other";
}

/** Installer offline membawa komponen AI (sejak 0.1.7); installer biasa mengunduhnya dari aplikasi. @param {string} name */
export function isOffline(name) {
  return /-offline\.(exe|dmg|msix)$/i.test(name);
}

/** @param {string} name @returns {"windows" | "macos" | null} */
export function assetPlatform(name) {
  const n = name.toLowerCase();
  return n.includes("win-x64") ? "windows" : n.includes("macos-arm64") ? "macos" : null;
}

/** Parse format `sha256sum`: "<64 hex>  <nama>" (opsional "*" biner). @param {string} text */
export function parseSha256Sums(text) {
  /** @type {Record<string, string>} */
  const out = {};
  for (const line of text.split(/\r?\n/)) {
    const m = line.trim().match(/^([0-9a-fA-F]{64})\s+\*?(.+)$/);
    if (m) out[m[2].trim()] = m[1].toLowerCase();
  }
  return out;
}

/**
 * @param {any[]} raw respons /releases
 * @param {Record<string, Record<string, string>>} sums tag → (nama aset → sha256)
 * @returns {Release[]}
 */
export function normalizeReleases(raw, sums = {}) {
  return raw
    .filter((r) => !r.draft)
    .map((r) => ({
      tag: String(r.tag_name),
      name: String(r.name || r.tag_name),
      url: String(r.html_url),
      publishedAt: r.published_at ?? null,
      prerelease: Boolean(r.prerelease),
      notes: typeof r.body === "string" ? r.body : "",
      assets: (r.assets || [])
        .filter((a) => a.state === undefined || a.state === "uploaded")
        .map((a) => ({
          name: String(a.name),
          size: Number(a.size) || 0,
          url: String(a.browser_download_url),
          kind: assetKind(String(a.name)),
          offline: isOffline(String(a.name)),
          platform: assetPlatform(String(a.name)),
          sha256: sums[r.tag_name]?.[a.name] ?? (typeof a.digest === "string" && a.digest.startsWith("sha256:") ? a.digest.slice(7) : null),
          // Jumlah unduhan berkas menurut GitHub (bukan jumlah orang unik); dibaca saat situs dibangun.
          downloads: Number(a.download_count) || 0,
        })),
    }))
    .sort((a, b) => String(b.publishedAt).localeCompare(String(a.publishedAt)));
}

/** @param {string} url @param {Record<string,string>} headers */
async function getText(url, headers) {
  const res = await fetch(url, { headers });
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.text();
}

/** @type {Promise<ReleaseData> | null} */
let cache = null;

/** @returns {Promise<ReleaseData>} */
export function loadReleases() {
  cache ??= (async () => {
    const fetchedAt = new Date().toISOString();
    const fixture = process.env.CITENALAR_RELEASES_JSON;
    if (fixture) {
      const { readFile } = await import("node:fs/promises");
      const data = JSON.parse(await readFile(fixture, "utf8"));
      return { releases: normalizeReleases(data.releases, data.sums), error: null, fetchedAt, source: `fixture:${fixture}` };
    }
    /** @type {Record<string,string>} */
    const headers = { Accept: "application/vnd.github+json", "User-Agent": "citenalar-website-build" };
    if (process.env.GITHUB_TOKEN) headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
    const api = `https://api.github.com/repos/${REPO}/releases?per_page=20`;
    try {
      let rawText;
      try {
        rawText = await getText(api, headers);
      } catch (e) {
        // Token tidak valid tidak boleh menyembunyikan data publik: ulangi tanpa token
        if (!headers.Authorization || !String(e).includes("HTTP 401")) throw e;
        delete headers.Authorization;
        rawText = await getText(api, headers);
      }
      const raw = JSON.parse(rawText);
      /** @type {Record<string, Record<string, string>>} */
      const sums = {};
      for (const r of raw) {
        const s = (r.assets || []).find((/** @type {any} */ a) => a.name.toLowerCase() === "sha256sums.txt");
        if (!r.draft && s) sums[r.tag_name] = parseSha256Sums(await getText(s.browser_download_url, { "User-Agent": headers["User-Agent"] }));
      }
      return { releases: normalizeReleases(raw, sums), error: null, fetchedAt, source: "github-api" };
    } catch (e) {
      console.warn(`[releases] gagal membaca GitHub Releases: ${e}`);
      if (process.env.CITENALAR_RELEASES_STRICT === "1") throw e;
      return { releases: [], error: String(e instanceof Error ? e.message : e), fetchedAt, source: "github-api" };
    }
  })();
  return cache;
}

/**
 * Total unduhan installer (Windows + macOS) di semua rilis yang dipublikasikan. Checksum dan berkas lain
 * tidak dihitung. @param {Release[]} releases
 */
export function installerDownloads(releases) {
  return releases
    .flatMap((r) => r.assets)
    .filter((a) => a.kind === "windows" || a.kind === "macos")
    .reduce((n, a) => n + a.downloads, 0);
}
