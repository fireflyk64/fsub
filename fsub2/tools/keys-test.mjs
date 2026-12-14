// Headless test of the one-player page's keys (web/index.html): what each presses in the menu, in
// a race and after it.  Run by tools/split-test.sh with TEST=keys-test.mjs.
//
//   node tools/keys-test.mjs SITE_URL SYM_FILE
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const [siteUrl, symFile] = process.argv.slice(2);
const require = createRequire(path.join(process.env.PLAYWRIGHT_DIR || process.cwd(), "package.json"));
const { chromium } = require("playwright");
const sym = Object.fromEntries(fs.readFileSync(symFile, "utf8").split("\n")
  .map((l) => /^[0-9a-f]+:([0-9a-f]{4}) (\S+)$/i.exec(l)).filter(Boolean).map((m) => [m[2], parseInt(m[1], 16)]));
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };
const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));
const page = await (await browser.newContext({ viewport: { width: 1400, height: 800 } })).newPage();
page.on("pageerror", (err) => check("no error in the page", false, String(err)));
await page.goto(siteUrl + (process.env.QUERY || ""));
await page.waitForFunction(() => window.__gb, null, { timeout: 20000 });
const rd = (name) => page.evaluate((a) => window.__gb.m._emulator_read_mem(window.__gb.e, a), sym[name]);
const wr = (name, v) => page.evaluate(([a, v]) => window.__gb.m._emulator_write_mem(window.__gb.e, a, v), [sym[name], v]);
const until = async (name, f, secs = 15) => { for (let i = 0; i < secs * 20; i++) { if (f(await rd(name))) return true; await sleep(0.05); } return false; };
const down = (k) => page.keyboard.down(k), up = (k) => page.keyboard.up(k);
const press = async (k) => { await down(k); await sleep(0.12); await up(k); await sleep(0.2); };
const speedHi = async () => page.evaluate((a) => window.__gb.m._emulator_read_mem(window.__gb.e, a + 1), sym.wSpeed);

await until("wInMenu", (v) => v === 1); await sleep(0.5);
const row0 = await rd("wMenuRow");
await press("ArrowDown"); const row1 = await rd("wMenuRow");
await press("ArrowUp");
check("menu: down and up move the cursor", row1 === row0 + 1 && await rd("wMenuRow") === row0, [row0, row1]);

// the number pad is the arrows too (as Num Lock on and off send it: only the key's place counts)
await press("Numpad2"); const n1 = await rd("wMenuRow"); await press("Numpad5"); const n2 = await rd("wMenuRow"); await press("Numpad8"); await press("Numpad8");
check("menu: the number pad moves the cursor too", n1 === row0 + 1 && n2 === row0 + 2 && await rd("wMenuRow") === row0, [n1, n2]);
// the page does not scroll, and HELP is a window over it that moves nothing
const layout = () => page.evaluate(() => JSON.stringify(["#top", "#msg", "#screen", "#stick", "#acts"].map((q) => { const b = document.querySelector(q).getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; }).concat([[scrollX, scrollY, document.documentElement.scrollHeight - innerHeight, document.documentElement.scrollWidth - innerWidth]])));
const helpUp = () => page.evaluate(() => !document.getElementById("help").hidden);
const was = await layout();
await page.mouse.wheel(0, 400); await sleep(0.2);
check("the page does not scroll", await layout() === was && JSON.parse(was).at(-1).every((v) => v === 0), JSON.parse(was).at(-1));
await page.click("#helpBtn"); check("HELP opens, and nothing moves", await helpUp() && await layout() === was);
await press("ArrowDown"); check("  ... the keys are still the game's", await rd("wMenuRow") === row0 + 1 && await helpUp()); await press("ArrowUp");
check("  ... all of it fits without scrolling", await page.evaluate(() => { const t = document.getElementById("helpText"); return t.scrollHeight <= t.clientHeight; }));
check("GHOST and GUIDE are not offered (this ROM has not what they read)", await page.evaluate(() => ["ghostBtn", "guideBtn"].every((i) => document.getElementById(i).offsetParent === null)));
await page.setViewportSize({ width: 1000, height: 420 }); await sleep(0.2); await page.mouse.move(500, 250); await page.mouse.wheel(0, 300); await sleep(0.3);
check("  ... in a low window its text scrolls, the page does not", await page.evaluate(() => document.getElementById("helpText").scrollTop > 0 && scrollY === 0 && document.documentElement.scrollHeight <= innerHeight));
await page.setViewportSize({ width: 1400, height: 800 }); await sleep(0.2);
await page.click("#helpClose"); check("  ... its x shuts it", !await helpUp());
await page.click("#helpBtn"); await press("Escape"); check("  ... and Esc", !await helpUp() && await layout() === was);
// (the button just clicked does not take Space or Enter from the game: a race starts below)

const race = async (key) => { await press(key); const in_ = await until("wInMenu", (v) => v === 0); await down("ArrowUp"); return in_ && await until("wState", (v) => v === 0); };
check("menu: Space starts", await race("Space"));
const boosts = await rd("wBoosts");
await sleep(2.5);
check("race: the up arrow is the gas", await speedHi() >= 4, await speedHi());
check("race: it fires no boost", await rd("wBoosts") === boosts && await rd("wBoost") === 0, boosts);
const engine = await rd("wEngine");
await wr("wBoosts", 1); await press("Enter");
check("race: Enter, with the up arrow held, fires the boost", await rd("wBoosts") === 0 && await rd("wBoost") > 0, await rd("wBoost"));
check("race: ... and the race goes on", await rd("wInMenu") === 0 && await rd("wState") === 0 && await speedHi() >= 4);
await press("ShiftLeft"); check("race: Shift is the engine's sound, as before", await rd("wEngine") !== engine); await press("ShiftLeft");
const engineWas = await rd("wEngine");
for (const [a, b] of [["Enter", "ShiftRight"], ["ShiftRight", "Enter"]]) for (let i = 0; i < 3; i++) { await down(a); await sleep(0.06); await down(b); await sleep(0.1); await up(a); await up(b); await sleep(0.06); }
await sleep(0.6); check("race: mashing Enter and the right Shift together is not the way to the menu, nor the engine's sound", await rd("wInMenu") === 0 && await rd("wEngine") === engineWas);
await up("ArrowUp"); await sleep(0.5);
// (read once nobody has taken the wheel: for a few frames off a rail the game ignores the keys)
const keys = async (k) => { await down(k); let v = 0, none = 0; for (let i = 0; i < 12 && !v; i++) { await sleep(0.05); v = await rd("wDKeys"); if (!v && await rd("wNoControl")) none++; } await up(k); await sleep(0.1); return [k, v, none]; };
const got = []; for (const k of ["KeyX", "Space", "ArrowUp", "Numpad8", "KeyZ", "ArrowDown", "Numpad2", "Numpad5"]) got.push(await keys(k));
check("race: X, Space and up (the arrows and the number pad) are the gas, Z and down the brake", got.every(([, v], i) => v & (i < 4 ? 2 : 128)), got);
const lr = []; for (const k of ["ArrowLeft", "Numpad4", "ArrowRight", "Numpad6"]) lr.push(await keys(k));
check("race: left and right steer, on the arrows and on the number pad", lr.every(([, v], i) => v & (i < 2 ? 32 : 16)), lr);

// back to the menu, in either order, with the gas still held
for (const [a, b] of [["Enter", "ShiftLeft"], ["ShiftLeft", "Enter"]]) {
  await down("ArrowUp"); await sleep(0.2); await down(a); await sleep(0.08); await down(b);
  const there = await until("wInMenu", (v) => v === 1, 4);
  await sleep(0.8); const row = await rd("wMenuRow");
  check(`${a} then ${b}, the up arrow held: the menu, and it stays there, its cursor where it was`, there && await rd("wInMenu") === 1 && row === row0, row);
  await up(a); await up(b); await up("ArrowUp"); await sleep(0.2);
  await press("ArrowDown"); check("  ... and the arrows move the cursor again", await rd("wMenuRow") === row0 + 1); await press("ArrowUp");
  check("  ... and a race starts", await race("Enter")); await up("ArrowUp");
}
// Enter held, or pressed, as the race ends does not start it again; a little later it does
await down("Enter"); await sleep(0.1); await wr("wHealth", 0);
const over = await until("wState", (v) => v >= 2, 6); await up("Enter"); await sleep(0.1); await press("Enter"); await sleep(0.5);
check("wrecked, Enter held and pressed again at once: still there", over && await rd("wInMenu") === 0 && await rd("wState") >= 2, await rd("wState"));
await sleep(1); await press("Enter");
check("after the race: Enter is the same race again", await until("wState", (v) => v < 2, 4) && await rd("wInMenu") === 0);
await until("wState", (v) => v === 0); await wr("wHealth", 0); await until("wState", (v) => v >= 2, 6); await sleep(0.5); await press("ShiftRight"); await sleep(0.5);
check("after the race: the right Shift does nothing", await rd("wInMenu") === 0 && await rd("wState") >= 2);
await press("ShiftLeft");
check("after the race: the left Shift is the menu", await until("wInMenu", (v) => v === 1, 4));
await browser.close();
console.log(failures ? `${failures} FAILED` : "all ok"); process.exit(failures ? 1 : 0);
