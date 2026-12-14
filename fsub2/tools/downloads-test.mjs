// The ROM links of both pages, clicked as a player does: the address shown on hovering, the name it
// is saved under and the file itself (against the builds).  Needs a site laid out as deploy-web.sh
// leaves it (SITE_URL/fsub/ and SITE_URL/fsubgb/).
//
//   node tools/downloads-test.mjs SITE_URL COLOR_ROM GB_ROM
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";

const [site, colorRom, gbRom] = process.argv.slice(2);
const require = createRequire(path.join(process.env.PLAYWRIGHT_DIR || process.cwd(), "package.json"));
const { chromium } = require("playwright");
const sha = (file) => createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const want = { "fsub.gbc": sha(colorRom), "fsub.gb": sha(gbRom) };
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox"] });
let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };
for (const [where, plays] of [["fsub/", "fsub.gbc"], ["fsubgb/", "fsub.gb"], ["fsub/?build=gb", "fsub.gb"]]) {
  const page = await (await browser.newContext({ viewport: { width: 1400, height: 800 }, acceptDownloads: true })).newPage();
  // (as written, before the page's script has run: somebody quick, or a crawler)
  const html = await (await page.request.get(new URL(where, site).href)).text();
  const written = [...new Set([...html.matchAll(/href="([^"]+\.gbc?)"/g)].map((m) => new URL(m[1], new URL(where, site)).href))];
  const there = await Promise.all(written.map(async (u) => (await page.request.head(u)).status()));
  check(`${where} the ROM links as written are there`, written.length === 2 && there.every((s) => s === 200), written.map((u) => new URL(u).pathname));
  const loaded = []; page.on("response", (r) => { if (/\.gbc?$/.test(new URL(r.url()).pathname)) loaded.push(r); });
  await page.goto(new URL(where, site).href);
  await page.waitForFunction(() => window.__gb, null, { timeout: 40000 });
  const played = createHash("sha256").update(await loaded[0].body()).digest("hex");
  check(`${where} plays the ROM of its Game Boy`, loaded.length === 1 && played === want[plays], path.basename(loaded[0].url()));
  for (const [id, name, inHelp] of [["rom", "fsub.gbc"], ["romgb", "fsub.gb"], ["rom2", "fsub.gbc", true], ["rom2gb", "fsub.gb", true]]) {
    if (inHelp && await page.evaluate(() => document.getElementById("help").hidden)) await page.click("#helpBtn");
    const href = await page.evaluate((i) => document.getElementById(i).href, id);
    const [download] = await Promise.all([page.waitForEvent("download", { timeout: 30000 }), page.click("#" + id)]);
    const file = await download.path();
    check(`${where} ${inHelp ? "help" : "top bar"}: the address and the saved file are both ${name}, and it is the right ROM`,
      path.basename(new URL(href).pathname) === name && download.suggestedFilename() === name && sha(file) === want[name], [new URL(href).pathname, download.suggestedFilename(), sha(file).slice(0, 12)]);
  }
  await page.context().close();
}
await browser.close();
console.log(failures ? `${failures} FAILED` : "all ok"); process.exit(failures ? 1 : 0);
