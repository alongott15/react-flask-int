// Rasterise public/icons/favicon.svg into the PNG icons iOS and the manifest need.
// Usage: node scripts/make-icons.mjs  (requires Playwright + Chromium)
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const here = dirname(fileURLToPath(import.meta.url));
const iconsDir = join(here, "..", "public", "icons");
const svg = readFileSync(join(iconsDir, "favicon.svg"), "utf8");

const targets = [
  { file: "icon-192.png", size: 192, pad: 0, radius: true },
  { file: "icon-512.png", size: 512, pad: 0, radius: true },
  { file: "apple-touch-icon.png", size: 180, pad: 0, radius: false },
  { file: "maskable-512.png", size: 512, pad: 0.1, radius: false },
];

const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 1 });
for (const t of targets) {
  // iOS and maskable icons must be full-bleed (no transparent rounded corners).
  const body = t.radius ? svg : svg.replace('rx="112"', 'rx="0"');
  const inner = Math.round(t.size * (1 - t.pad * 2));
  await page.setViewportSize({ width: t.size, height: t.size });
  await page.setContent(`<html><body style="margin:0;background:#03040b;display:grid;place-items:center;width:${t.size}px;height:${t.size}px">
    <div style="width:${inner}px;height:${inner}px">${body.replace("<svg ", `<svg width="${inner}" height="${inner}" `)}</div></body></html>`);
  await page.screenshot({ path: join(iconsDir, t.file), omitBackground: t.radius });
  console.log("wrote", t.file);
}
await browser.close();
