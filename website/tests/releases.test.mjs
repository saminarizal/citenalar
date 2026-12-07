import assert from "node:assert/strict";
import { test } from "node:test";
import { assetKind, assetPlatform, installerDownloads, isOffline, normalizeReleases, parseSha256Sums } from "../src/lib/releases.mjs";

const H = "a".repeat(64);

test("asset kinds", () => {
  assert.equal(assetKind("CiteNalar-win-x64.exe"), "windows");
  assert.equal(assetKind("CiteNalar-macos-arm64.dmg"), "macos");
  assert.equal(assetKind("SHA256SUMS.txt"), "checksums");
  assert.equal(assetKind("sbom.cdx.json"), "other");
});

test("offline installers and the AI component (since 0.1.7)", () => {
  assert.equal(assetKind("CiteNalar-win-x64-offline.exe"), "windows");
  assert.equal(assetKind("CiteNalar-macos-arm64-offline.dmg"), "macos");
  assert.equal(assetKind("CiteNalar-ml-win-x64.tar.br"), "ai");
  assert.equal(assetKind("CiteNalar-ml-macos-arm64.tar.br"), "ai");
  assert.equal(isOffline("CiteNalar-win-x64-offline.exe"), true);
  assert.equal(isOffline("CiteNalar-win-x64.exe"), false);
  assert.equal(assetPlatform("CiteNalar-ml-macos-arm64.tar.br"), "macos");
  assert.equal(assetPlatform("CiteNalar-win-x64-offline.exe"), "windows");
  assert.equal(assetPlatform("SHA256SUMS.txt"), null);
});

test("parse sha256sums", () => {
  const s = parseSha256Sums(`${H.toUpperCase()}  CiteNalar-win-x64.exe\r\n${"b".repeat(64)} *CiteNalar-macos-arm64.dmg\nnoise\n`);
  assert.deepEqual(s, { "CiteNalar-win-x64.exe": H, "CiteNalar-macos-arm64.dmg": "b".repeat(64) });
});

test("drafts are hidden, hashes come only from SHA256SUMS or GitHub digest", () => {
  const raw = [
    { tag_name: "v0.2.0", draft: true, assets: [{ name: "CiteNalar-win-x64.exe", size: 1, browser_download_url: "u" }] },
    {
      tag_name: "v0.1.0", name: "", html_url: "h", published_at: "2026-01-01T00:00:00Z", prerelease: true,
      assets: [
        { name: "CiteNalar-win-x64.exe", size: 10, browser_download_url: "w", state: "uploaded" },
        { name: "CiteNalar-macos-arm64.dmg", size: 20, browser_download_url: "m", digest: `sha256:${"c".repeat(64)}` },
        { name: "partial.bin", size: 1, browser_download_url: "p", state: "open" },
      ],
    },
  ];
  const r = normalizeReleases(raw, { "v0.1.0": { "CiteNalar-win-x64.exe": H } });
  assert.equal(r.length, 1);
  assert.equal(r[0].name, "v0.1.0");
  assert.deepEqual(r[0].assets.map((a) => [a.name, a.kind, a.sha256]), [
    ["CiteNalar-win-x64.exe", "windows", H],
    ["CiteNalar-macos-arm64.dmg", "macos", "c".repeat(64)],
  ]);
});

test("download counts: per file, installers only in the total", () => {
  const raw = [
    {
      tag_name: "v0.1.1", html_url: "h", published_at: "2026-12-06T00:00:00Z", prerelease: true,
      assets: [
        { name: "CiteNalar-win-x64.exe", size: 1, browser_download_url: "w", download_count: 12 },
        { name: "CiteNalar-macos-arm64.dmg", size: 1, browser_download_url: "m", download_count: 5 },
        { name: "SHA256SUMS.txt", size: 1, browser_download_url: "s", download_count: 40 },
      ],
    },
    {
      tag_name: "v0.1.0", html_url: "h", published_at: "2026-12-05T00:00:00Z", prerelease: true,
      assets: [{ name: "CiteNalar-win-x64.exe", size: 1, browser_download_url: "w0" }],
    },
  ];
  const r = normalizeReleases(raw);
  assert.deepEqual(r[0].assets.map((a) => a.downloads), [12, 5, 40]);
  assert.equal(r[1].assets[0].downloads, 0);
  assert.equal(installerDownloads(r), 17);
});
