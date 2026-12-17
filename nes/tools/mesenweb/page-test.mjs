// Headless test of the NES page (web/index.html): both cartridges load and run at the
// console's rate; player 1's keys and player 2's reach their own controllers, remapped as on
// the Game Boy page (in a race the up arrow / W the gas, Enter / Tab the boost); MODE SPLIT
// races two; Esc goes back to the menu; a second gamepad is player 2's; the TV picture; the
// touch layout.  Run by tools/mesenweb/page-test.sh.
//   node page-test.mjs SITE_URL
import path from "node:path";
import { createRequire } from "node:module";
const [siteUrl] = process.argv.slice(2);
const require = createRequire(path.join(process.env.PLAYWRIGHT_DIR || process.cwd(), "package.json"));
const { chromium } = require("playwright");
const shots = process.env.SHOT_DIR || ".";
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };
const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));
const B = { B: 1, select: 4, start: 8, up: 16, down: 32, left: 64, right: 128, A: 256 };

const context = await browser.newContext({ viewport: { width: 1400, height: 860 } });
// a fake second gamepad (player 2's), its button 0 (the gas) held while window.__pad2 is set
await context.addInitScript(() => {
  const mk = (i, on) => ({ id: "test pad " + i, index: i, connected: true, axes: [0, 0, 0, 0],
    buttons: Array.from({ length: 17 }, (_, n) => ({ pressed: on && n === 0, value: on && n === 0 ? 1 : 0 })) });
  navigator.getGamepads = () => window.__pads ? [mk(0, false), mk(1, !!window.__pad2)] : [];
});
const page = await context.newPage();
const errs = []; page.on("pageerror", (e) => errs.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); });
await page.goto(siteUrl + "?cart=mmc5");
await page.waitForFunction(() => window.fsubNes && window.fsubNes.emu, null, { timeout: 30000 });
const frames = () => page.evaluate(() => window.fsubNes.emu.m._nes_frames());
const rateCheck = async (what) => {
  const a = await page.evaluate(() => ({ f: window.fsubNes.emu.m._nes_frames(), ...window.fsubNes.stats, t: performance.now() }));
  await sleep(3);
  const b = await page.evaluate(() => ({ f: window.fsubNes.emu.m._nes_frames(), ...window.fsubNes.stats, t: performance.now(), sound: window.fsubNes.sound }));
  const fps = (b.f - a.f) / (b.t - a.t) * 1000, ms = (b.busy - a.busy) / (b.frames - a.frames);
  check(what + ": runs at the console's rate", fps > 55 && fps < 65, { fps: +fps.toFixed(1), msPerFrame: +ms.toFixed(2), ticksPerSec: +((b.ticks - a.ticks) / (b.t - a.t) * 1000).toFixed(1), sound: b.sound });
};
await sleep(2);   // (the first seconds: the wasm compiled further, the page settling)
await rateCheck("MMC5 menu");
const ph = (i) => page.evaluate((i) => window.fsubNes.phase(i), i);
const cur = (i) => page.evaluate((i) => window.fsubNes.seats[i].cur, i);
check("MMC5: the menu", (await ph(0)) === "menu");
await page.screenshot({ path: shots + "/mmc5-menu.png" });
// two players: MODE SPLIT (wMode, player 1's work RAM), then Enter
await page.evaluate(() => { window.fsubNes.emu.sram()[0x203] = 2; });
await page.keyboard.press("Enter"); await sleep(1.5);
check("split: Enter starts a race", (await ph(0)) === "race", await ph(0));
check("split: on", await page.evaluate(() => window.fsubNes.splitOn()));
await page.keyboard.down("ArrowUp"); await page.keyboard.down("KeyW"); await sleep(0.2);
check("P1 ↑ is the gas (B) on controller 1", (await cur(0)) === B.B, await cur(0));
check("P2 W is the gas (B) on controller 2", (await cur(1)) === B.B, await cur(1));
await page.keyboard.down("Enter"); await page.keyboard.down("Tab"); await page.keyboard.down("KeyA"); await sleep(0.2);
check("P1 Enter is the boost (up)", (await cur(0)) === (B.B | B.up), await cur(0));
check("P2 Tab + A: boost and left", (await cur(1)) === (B.B | B.up | B.left), await cur(1));
await page.keyboard.up("Enter"); await page.keyboard.up("Tab"); await page.keyboard.up("KeyA");
await rateCheck("split race");
await page.screenshot({ path: shots + "/mmc5-split.png" });
await page.keyboard.up("ArrowUp"); await page.keyboard.up("KeyW"); await sleep(0.2);
check("keys up: both controllers free", (await cur(0)) === 0 && (await cur(1)) === 0, [await cur(0), await cur(1)]);
await page.evaluate(() => { window.__pads = true; window.__pad2 = true; }); await sleep(0.3);
check("second gamepad: player 2's gas", (await cur(1)) === B.B && (await cur(0)) === 0, [await cur(0), await cur(1)]);
await page.evaluate(() => { window.__pad2 = false; }); await sleep(0.3);
await page.keyboard.press("Escape"); await sleep(1.5);
check("Esc: back to the menu", (await ph(0)) === "menu", await ph(0));
// one player: Enter, the gas held, the race moves
await page.evaluate(() => { window.fsubNes.emu.sram()[0x203] = 0; });
await page.keyboard.press("Enter"); await sleep(1.5);
check("one player: a race, no split", (await ph(0)) === "race" && !(await page.evaluate(() => window.fsubNes.splitOn())));
await page.keyboard.down("ArrowUp"); await sleep(2); await rateCheck("MMC5 race"); await page.keyboard.up("ArrowUp");
await page.screenshot({ path: shots + "/mmc5-race.png" });
// the TV picture
await page.click("#skinBtn"); await sleep(0.5);
const tv = await page.evaluate(() => [window.fsubNes.emu.m._nes_fb_w(), window.fsubNes.emu.m._nes_fb_h(), document.body.classList.contains("tv")]);
check("TV: Mesen's NTSC filter (wider picture)", tv[0] > 256 && tv[2], tv);
await page.screenshot({ path: shots + "/mmc5-tv.png" });
await page.click("#skinBtn"); await sleep(0.3);
// the other cartridge
await page.click('[data-cart="solo"]');
await page.waitForFunction(() => window.fsubNes.emu && window.fsubNes.emu.name === "solo", null, { timeout: 30000 });
await rateCheck("MMC3 menu");
check("MMC3: in the address", page.url().includes("cart=solo"), page.url());
await page.keyboard.press("Enter"); await sleep(1.5);
check("MMC3: Enter starts a race", (await ph(0)) === "race", await ph(0));
await page.keyboard.down("ArrowUp"); await sleep(2); await rateCheck("MMC3 race"); await page.keyboard.up("ArrowUp");
await page.screenshot({ path: shots + "/solo-race.png" });
await page.reload(); await page.waitForFunction(() => window.fsubNes.emu, null, { timeout: 30000 });
check("MMC3 remembered on reload", await page.evaluate(() => window.fsubNes.emu.name) === "solo");
check("no page errors", errs.length === 0, errs.slice(0, 3));
await context.close();
// a phone
const phone = await browser.newContext({ viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true });
const pp = await phone.newPage();
await pp.goto(siteUrl);
await pp.waitForFunction(() => window.fsubNes && window.fsubNes.emu, null, { timeout: 30000 });
await sleep(1);
const vis = await pp.evaluate(() => ["#pads", "#gas", "#stick"].map((s) => getComputedStyle(document.querySelector(s)).display !== "none"));
check("phone: touch pads shown", vis.every(Boolean), vis);
const box = await pp.evaluate(() => { const r = document.querySelector("#screen").getBoundingClientRect(); return [r.width, r.height]; });
check("phone: the screen fits", box[0] <= 390 && box[0] > 250, box);
await pp.screenshot({ path: shots + "/phone.png" });
await phone.close();
await browser.close();
console.log(failures ? `${failures} FAILED` : "all ok");
process.exit(failures ? 1 : 0);
