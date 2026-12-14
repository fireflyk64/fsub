// Headless test of the split-screen page (web/split.html): two Game Boys in one page, linked
// inside it.  Checks that it opens no connection, that the two menus stay one menu (and each
// player keeps a car of their own), that one player's start takes both to a linked race, that
// each player's keys drive only their own car, that only player 1's Game Boy plays the song,
// and that Esc takes both back to the menu.  Run by tools/split-test.sh.
//
//   node tools/split-test.mjs SITE_URL SYM_FILE
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const [siteUrl, symFile] = process.argv.slice(2);
const require = createRequire(path.join(process.env.PLAYWRIGHT_DIR || process.cwd(), "package.json"));
const { chromium } = require("playwright");
const sym = Object.fromEntries(fs.readFileSync(symFile, "utf8").split("\n")
  .map((l) => /^[0-9a-f]+:([0-9a-f]{4}) (\S+)$/i.exec(l)).filter(Boolean).map((m) => [m[2], parseInt(m[1], 16)]));
const shots = process.env.SHOT_DIR || ".";
const query = process.env.QUERY || "";
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };
const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));
const until = async (fn, secs = 15) => { for (let i = 0; i < secs * 10; i++) { if (await fn()) return true; await sleep(0.1); } return false; };

// The one-player page offers it on a desktop, and not on a phone.
for (const phone of [false, true]) {
  const context = await browser.newContext(phone ? { viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true } : { viewport: { width: 1400, height: 800 } });
  const page = await context.newPage();
  await page.goto(siteUrl + query);
  await page.waitForFunction(() => window.__gb, null, { timeout: 20000 });
  const shown = await page.locator("#splitBtn").isVisible();
  check(phone ? "phone: no SPLIT button" : "desktop: the one-player page has a SPLIT button", shown === !phone, await page.locator("#splitBtn").getAttribute("href"));
  if (!phone) { await page.click("#splitBtn"); check("... which opens the split page", await until(() => page.url().includes("split.html"), 5), page.url()); }
  await context.close();
}

const context = await browser.newContext({ viewport: { width: 1400, height: 800 } });
const page = await context.newPage();
const sockets = [], requests = [];
page.on("websocket", (ws) => sockets.push(ws.url()));
page.on("request", (r) => { if (!r.url().startsWith(siteUrl)) requests.push(r.url()); });
page.on("pageerror", (e) => { failures++; console.log(`PAGE ERROR: ${e.message}`); });
page.on("console", (m) => { if (process.env.VERBOSE) console.log("  | " + m.text()); });
await page.goto(siteUrl + "split.html" + query);
await page.waitForFunction(() => window.__split && window.__split.state().booted, null, { timeout: 20000 });
const rd = (i, name, off = 0) => page.evaluate(([i, a]) => window.__split.gbs[i].rd(a), [i, typeof name === "number" ? name : sym[name] + off]);
const both = async (name, off = 0) => [await rd(0, name, off), await rd(1, name, off)];
const press = async (key, ms = 90) => { await page.keyboard.down(key); await sleep(ms / 1000); await page.keyboard.up(key); await sleep(0.15); };
const shot = (name) => page.screenshot({ path: path.join(shots, name + ".png") });
const colour = sym.wColour !== undefined && !query.includes("build=gb");

await sleep(0.5);
const seats = await page.evaluate(() => [...document.querySelectorAll(".seat")].map((e) => [Math.round(e.getBoundingClientRect().x), e.querySelector("canvas").id, e.querySelector("b").textContent, e.querySelector("kbd").textContent]));
check("player 2 (W A S D) is on the left, player 1 (the arrows) on the right", seats[0][0] < seats[1][0] && seats.map((x) => x.slice(1).join()).join(" ") === "screen2,PLAYER 2,A screen1,PLAYER 1,←", seats);
check("both in the menu, MODE set to LINK on both", (await both("wInMenu")).join() === "1,1" && (await both("wMode")).join() === "2,2", [await both("wInMenu"), await both("wMode")]);
check("no connection opened, nothing fetched from elsewhere", sockets.length === 0 && requests.length === 0, [sockets, requests]);

// One menu: player 2 changes the track, player 1 the rivals (and the colour).
await press("KeyD"); await press("KeyD");
check("player 2 picks the track (A D): both menus have it", (await both("wTrack")).join() === "2,2", await both("wTrack"));
await press("ArrowDown"); await press("ArrowDown"); await press("ArrowLeft");
const level = await both("wLevel");
check("player 1 picks the rivals (arrows): both menus have it", level[0] === level[1], level);
if (colour) {
  await press("ArrowUp"); await press("ArrowUp"); await press("ArrowUp"); await press("ArrowRight");   // (round to COLOUR)
  const c = await both("wColour");
  check("player 1 picks the colour: both menus have it", c[0] === c[1] && c[0] > 0, c);
}
await press("KeyS"); await press("KeyD");   // player 2: down to CAR, the next car
check("each player's car is their own", (await both("wCar")).join() === "0,1", await both("wCar"));
await press("ArrowDown"); await press("ArrowDown"); await press("ArrowDown"); await press("ArrowDown"); await press("ArrowRight");   // player 1 tries MODE
await sleep(0.3);
check("MODE stays LINK", (await both("wMode")).join() === "2,2", await both("wMode"));
await sleep(0.3);
await shot("split-menu");

// Player 1 starts: both go, and link by themselves.
await press("Enter");
check("Enter (player 1) takes both out of the menu", await until(async () => (await both("wInMenu")).join() === "0,0", 5), await both("wInMenu"));
check("the Game Boys link by themselves: player 1's calls", await until(async () => (await both("wLinked")).join() === "1,2", 10), await both("wLinked"));
check("the same track on both", (await both("wTrack")).join() === "2,2", await both("wTrack"));
// (linked, both start again from the grid: the countdown.  For a fifth of a second before it the
// states go 1, 0, 1 as each race is made over, so it is the countdown once it has lasted half of one)
let grid = 0;
check("both on the grid, the countdown running", await until(async () => { grid = (await both("wState")).join() === "1,1" ? grid + 1 : 0; return grid >= 5; }, 10));
await until(async () => (await both("wState")).join() === "0,0", 12);
check("the countdown over on both", (await both("wState")).join() === "0,0", await both("wState"));

// Each player's keys drive their own car only.
const speed = async (i) => (await rd(i, "wSpeed", 1));
if (sym.wSpeed !== undefined) {
  await page.keyboard.down("ArrowUp"); await sleep(1.5);
  const v = [await speed(0), await speed(1)];
  check("↑ accelerates player 1's car only", v[0] > 0 && v[1] === 0, v);
  await page.keyboard.down("KeyW"); await sleep(1.5);
  const w = [await speed(0), await speed(1)];
  check("W accelerates player 2's", w[1] > 0, w);
}
const keysNow = await both("hKeys");
await shot("split-race");
await sleep(2);
const stats = await page.evaluate(() => window.__split.gbs.map((g) => ({ state: g.cable.state, rx: g.cable.stats.rx, late: g.cable.stats.late })));
check("still linked, packets both ways", stats[0].state === "master" && stats[1].state === "slave" && stats[0].rx > 50 && stats[1].rx > 50, stats);
// Sound: player 1's Game Boy plays the song (channels 1 and 3 sound at some moment), player 2's never does.
const heard = [0, 0];
for (let i = 0; i < 40; i++) { const s = await both(0xff26); heard[0] |= s[0]; heard[1] |= s[1]; await sleep(0.05); }
check("the song plays on player 1's Game Boy only; player 2's keeps its engine", (heard[0] & 5) !== 0 && (heard[1] & 5) === 0 && (heard[1] & 2) !== 0, heard.map((h) => (h & 15).toString(2)));
await page.keyboard.up("ArrowUp"); await page.keyboard.up("KeyW");
await press("Backspace"); await press("ShiftRight"); await sleep(0.8);
check("Backspace and the right Shift, beside player 1's Enter, do not leave the race", (await both("wInMenu")).join() === "0,0");
if (process.env.VERBOSE) console.log("  keys held while driving (hKeys):", keysNow);

// The same race again (the race made over on player 2's Game Boy, to try it): both start again,
// and in colour both move on to the same next hour.
const c0 = colour ? await both("wColour") : [0, 0], g0 = await both("wGen");
await page.evaluate((a) => window.__split.gbs[1].wr(a, 2), sym.wState);
await press("Tab");
check("Tab, once the race is over: the same race again on both", await until(async () => { const g = await both("wGen"), st = await both("wState"); return g[1] !== g0[1] && st.join() === "1,1"; }, 5), [await both("wGen"), await both("wState"), await both("wLinked")]);
if (colour) { const c = await both("wColour"); check("... and the same next hour on both", c[0] === c[1] && c[1] === (c0[1] & 3) + 1, [c0, c]); }

// Esc: both back to the menu, the same menu.
await press("Escape");
check("Esc takes both back to the menu", await until(async () => (await both("wInMenu")).join() === "1,1", 5), await both("wInMenu"));
await sleep(0.5);
check("... with the same track, and MODE LINK", (await both("wTrack")).join() === "2,2" && (await both("wMode")).join() === "2,2", [await both("wTrack"), await both("wMode")]);
// Player 2 starts this time.
await press("Tab");
check("Tab (player 2) starts the race for both, linked again", await until(async () => (await both("wLinked")).join() === "1,2", 10), await both("wLinked"));
check("the page's top link goes back to the one-player page", (await page.locator("#solo").getAttribute("href")).startsWith("./"));

await browser.close();
console.log(failures ? `${failures} FAILED` : "all ok");
process.exit(failures ? 1 : 0);
