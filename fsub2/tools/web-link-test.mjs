// Headless test of fsub2's player's lobby and link (web/lobby.js, web/link.js), fsub's own
// test (fsub1/tools/web-link-test.mjs) made over for fsub2's memory:
// first that playing alone needs none of it (a fresh page, desktop or phone,
// opens no connection, and GAS starts a race); then two pages enter the
// lobby, chat, one asks the other to race, and their two Game Boys link
// through a race room and race; then leaving; then a friend's link.  Run by
// tools/web-link-test.sh, which starts the servers.
//
//   node tools/web-link-test.mjs PAGE_URL LOBBY_URL SYM_FILE
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const [pageUrl, lobbyUrl, symFile] = process.argv.slice(2);
const require = createRequire(path.join(process.env.PLAYWRIGHT_DIR || process.cwd(), "package.json"));
const { chromium } = require("playwright");
const sym = Object.fromEntries(fs.readFileSync(symFile, "utf8").split("\n")
  .map((l) => /^[0-9a-f]+:([0-9a-f]{4}) (\S+)$/i.exec(l)).filter(Boolean).map((m) => [m[2], parseInt(m[1], 16)]));
const shots = process.env.SHOT_DIR || ".";
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };
const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));

async function open(name, query = "", { phone = false, lobby = true } = {}) {
  const context = await browser.newContext(phone ? { viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true } : { viewport: { width: 1400, height: 800 } });
  const page = await context.newPage();
  page.logs = []; page.sockets = [];
  page.on("console", (m) => page.logs.push(m.text()));
  page.on("websocket", (ws) => page.sockets.push(ws.url()));
  page.on("pageerror", (e) => console.log(`[${name}] PAGE ERROR: ${e.message}`));
  await page.goto(`${pageUrl}?server=${encodeURIComponent(lobbyUrl)}${query}`);
  await page.waitForFunction(() => window.__gb && window.__gb.cable, null, { timeout: 20000 });
  page.label = name;
  if (lobby && !query.includes("race=")) await page.click("#lobbyBtn");
  return page;
}
const until = async (what, fn, secs = 15) => { for (let i = 0; i < secs * 10; i++) { if (await fn()) return true; await sleep(0.1); } return false; };
const hram = (page, name) => page.evaluate((a) => window.__gb.m._emulator_read_mem(window.__gb.e, a), sym[name]);
const cableState = (page) => page.evaluate(() => window.__gb.cable.state);
const text = (page, sel) => page.locator(sel).innerText();
async function press(page, key, ms = 120) { await page.keyboard.down(key); await sleep(ms / 1000); await page.keyboard.up(key); await sleep(0.12); }
// MODE to LINK with the arrows, then GAS (or a click on the START button, as a player might).
async function toLinkRace(page, { click = false } = {}) {
  await page.locator("canvas").click({ position: { x: 5, y: 5 } });   // (the keyboard to the game, not the name box)
  for (const k of ["ArrowDown", "ArrowDown", "ArrowDown", "ArrowRight", "ArrowRight"]) await press(page, k);   // (TRACK, CAR, RIVALS, MODE: LINK)
  if (click) await page.click("#top [data-k=start]"); else await press(page, "KeyX");   // the race screen, 2P
}

// Alone: nothing to do with the lobby, on a desktop or a phone.
const D = await open("D", "", { lobby: false });
await sleep(2);
check("desktop, fresh: the lobby shut and no connection to its server", !(await D.evaluate(() => document.body.classList.contains("lobby"))) && D.sockets.length === 0, D.sockets);
// LINK with nobody to link with: the lobby opens and says what is missing.
await toLinkRace(D);
check("alone in LINK mode: the lobby opens and says a second player is needed", await until("alone", async () => (await D.evaluate(() => document.body.classList.contains("lobby"))) && (await text(D, "#raceText")).startsWith("LINK needs a second player")),
  [await text(D, "#raceText"), await text(D, "#msg")]);
await D.screenshot({ path: path.join(shots, "d-link-alone.png") });
await D.context().close();
const P = await open("P", "", { phone: true, lobby: false });
await sleep(2);
check("phone, fresh: the lobby shut and no connection to its server", !(await P.evaluate(() => document.body.classList.contains("lobby"))) && P.sockets.length === 0, P.sockets);
const tapHold = async (sel, ms) => { const box = await P.locator(sel).boundingBox(); const x = box.x + box.width / 2, y = box.y + box.height / 2;
  const cdp = await P.context().newCDPSession(P);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] }); await sleep(ms / 1000);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] }); };
await tapHold("#gas", 150);
await sleep(1);
check("phone: a tap on GAS starts a race, alone", (await hram(P, "wInMenu")) === 0 && (await hram(P, "wMode")) === 0 && (await hram(P, "wLinked")) === 0, [await hram(P, "wInMenu"), await hram(P, "wMode")]);
const p0 = await P.evaluate((a) => window.__gb.m._emulator_read_mem(window.__gb.e, a + 1) | window.__gb.m._emulator_read_mem(window.__gb.e, a + 2) << 8, sym.wS);
await tapHold("#gas", 4000);
const p1 = await P.evaluate((a) => window.__gb.m._emulator_read_mem(window.__gb.e, a + 1) | window.__gb.m._emulator_read_mem(window.__gb.e, a + 2) << 8, sym.wS);
check("phone: holding GAS drives", p1 > p0 + 100, [p0, p1]);
await P.screenshot({ path: path.join(shots, "p-phone-solo.png") });
check("phone: still no connection to the lobby server", P.sockets.length === 0, P.sockets);
await P.context().close();

const A = await open("A"), B = await open("B");
check("both pages in the lobby", await until("lobby", async () => (await text(A, "#lobbyState")) === "2 here" && (await text(B, "#lobbyState")) === "2 here", 20),
  [await text(A, "#lobbyState"), await text(B, "#lobbyState")]);
await A.fill("#lobbyName", "Alice"); await A.locator("#lobbyName").dispatchEvent("change");
await B.fill("#lobbyName", "Bob"); await B.locator("#lobbyName").dispatchEvent("change");
check("each sees the other's name", await until("names", async () => (await text(A, "#roster")).includes("Bob") && (await text(B, "#roster")).includes("Alice")));

await A.fill("#chatInput", "anyone up for Neo City?"); await A.press("#chatInput", "Enter");
check("a line of chat arrives", await until("chat", async () => (await text(B, "#chatLog")).includes("Alice: anyone up for Neo City?")));
await B.fill("#chatInput", "see my site at example.com"); await B.press("#chatInput", "Enter");
await sleep(0.5);
check("a link is not sent", !(await text(A, "#chatLog")).includes("example") && (await text(B, "#chatHint")).includes("links"), await text(B, "#chatHint"));

// Bob is off on a race of his own (RACE mode) when Alice asks; he says yes.
await B.locator("canvas").click({ position: { x: 5, y: 5 } });
await press(B, "KeyX");
check("Bob races alone (RACE mode)", await until("solo", async () => (await hram(B, "wInMenu")) === 0 && (await hram(B, "wMode")) === 0), [await hram(B, "wInMenu"), await hram(B, "wMode")]);
await A.locator("#roster li", { hasText: "Bob" }).getByRole("button", { name: "Race" }).click();
check("Bob is asked", await until("ask", async () => B.locator("#ask").isVisible()));
await B.click("#askYes");
check("both in a race room, the cable plugged in", await until("race", async () => (await cableState(A)) !== "unplugged" && (await cableState(B)) !== "unplugged", 20), [await cableState(A), await cableState(B)]);
check("the lobby shows them racing", await until("busy", async () => (await text(A, "#roster")).includes("racing") || (await text(A, "#roster")).includes("race room")), await text(A, "#roster"));

// Alice is in the menu: paired, its MODE is set to LINK for her; GAS is all she presses.
check("paired in the menu: Alice's MODE set to LINK, and she is told to press GAS", await until("menu", async () => (await hram(A, "wMode")) === 2 && (await text(A, "#raceText")).startsWith("Press GAS to race Bob")),
  [await hram(A, "wMode"), await text(A, "#raceText")]);
check("Alice hosts: her track and rivals count", (await text(A, "#raceText")).includes("Your TRACK and RIVALS count"), await text(A, "#raceText"));
check("Bob, racing alone, is told how to get to the menu", (await text(B, "#raceText")).startsWith("You are racing alone: press SELECT+START"), await text(B, "#raceText"));
await A.locator("canvas").click({ position: { x: 5, y: 5 } });
await press(A, "KeyX");
check("Alice waits (2P), and is told Bob is racing alone", await until("2p", async () => (await A.evaluate(() => window.__gb.cable.listening())) && (await text(A, "#raceText")).includes("Bob is racing alone")), [await text(A, "#raceText")]);
await B.keyboard.down("ShiftLeft"); await B.keyboard.down("Enter"); await sleep(0.2); await B.keyboard.up("Enter"); await B.keyboard.up("ShiftLeft");
check("Bob in the menu: MODE set to LINK for him too", await until("bmenu", async () => (await hram(B, "wInMenu")) === 1 && (await hram(B, "wMode")) === 2 && (await text(B, "#raceText")).startsWith("Press GAS to race Alice")),
  [await hram(B, "wInMenu"), await hram(B, "wMode"), await text(B, "#raceText")]);
await B.screenshot({ path: path.join(shots, "b-menu-paired.png") });
await sleep(0.3);
await B.click("#top [data-k=start]");   // (a mouse click on START, as a player might)
// Nobody presses Start on the race screen: the host's page does, once both wait.
const linkedAs = async () => [await hram(A, "wLinked"), await hram(B, "wLinked")].join();
check("both waiting: linked by itself, Alice (the host) calling", await until("linked", async () => (await linkedAs()) === "1,2", 10),
  [await hram(A, "wLinked"), await hram(B, "wLinked"), await cableState(A), await cableState(B), await text(A, "#raceText")]);
check("the panel says so", (await text(A, "#raceText")).startsWith("Linked with Bob"), await text(A, "#raceText"));

// Race: both on the gas for 12 s.
await A.keyboard.down("KeyX"); await B.keyboard.down("KeyX");
const seen = { A: new Set(), B: new Set() };
let drops = 0;
for (let i = 0; i < 24; i++) {
  await sleep(0.5);
  for (const [n, p] of [["A", A], ["B", B]]) {
    seen[n].add(await p.evaluate((r) => { const g = window.__gb; const rd = (a) => g.m._emulator_read_mem(g.e, a); return rd(r + 1) | rd(r + 2) << 7; }, sym.wRemote));
    if ((await hram(p, "wLinked")) === 0) drops++;
  }
}
check("still linked after 12 s of racing", drops === 0 && (await linkedAs()) === "1,2", { drops });
check("each sees the other car move", seen.A.size > 15 && seen.B.size > 15, [seen.A.size, seen.B.size]);
const onRoad = (p) => p.evaluate((r) => { const g = window.__gb; let n = 0; for (let i = 0; i < 7; i++) if (!(g.m._emulator_read_mem(g.e, r + i * 16 + 15) & 0x40)) n++; return n; }, sym.wRivals);
check("three others on each road (the other player, a rival each)", (await onRoad(A)) === 3 && (await onRoad(B)) === 3, [await onRoad(A), await onRoad(B)]);
console.log("     cable", await A.evaluate(() => window.__gb.cable.stats), await B.evaluate(() => window.__gb.cable.stats));
await A.screenshot({ path: path.join(shots, "a-racing.png") });
await B.screenshot({ path: path.join(shots, "b-racing.png") });
await A.keyboard.up("KeyX"); await B.keyboard.up("KeyX");

// Bob leaves the race: Alice's cable comes out, her Game Boy gives up the link.
await B.click("#raceEnd");
check("Bob left: Alice's Game Boy drops the link", await until("drop", async () => (await cableState(A)) === "unplugged" && (await hram(A, "wLinked")) === 0, 10), [await cableState(A), await hram(A, "wLinked")]);
await A.click("#raceEnd");

// A friend's link: Alice invites, a third page opens the link.
await A.click("#invite");
const link = await until("link", async () => (await A.locator("#raceLink").getAttribute("href")) || false) && await A.locator("#raceLink").getAttribute("href");
check("an invitation link", /[?&]race=FSUB2-[A-Z0-9]{6}/.test(link || ""), link);
const C = await open("C", "&race=" + new URL(link).searchParams.get("race"));
check("the friend's page joins the race", await until("friend", async () => (await cableState(A)) !== "unplugged" && (await cableState(C)) !== "unplugged", 20), [await cableState(A), await cableState(C)]);
await A.screenshot({ path: path.join(shots, "a-friend.png") });

// Phone width: the lobby is a drawer.
await C.setViewportSize({ width: 390, height: 800 });
await C.click("#lobbyClose").catch(() => {});
await sleep(0.4);
await C.screenshot({ path: path.join(shots, "c-phone-shut.png") });
await C.click("#lobbyBtn"); await sleep(0.4);
await C.screenshot({ path: path.join(shots, "c-phone-open.png") });

for (const p of [A, B, C]) { const errs = p.logs.filter((l) => /error|exception/i.test(l)); if (errs.length) console.log(`[${p.label}] console:`, errs.slice(0, 5)); }
console.log(failures ? `${failures} FAILED` : "all ok");
await browser.close();
process.exit(failures ? 1 : 0);
