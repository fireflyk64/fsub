// Headless test of steering by touch (web/index.html): the page's own (the car follows the thumb),
// the thumb pad (the four-way arrow) and ?steer=arrows; and of the bar at the top, one line on a small iPhone.  Run by tools/split-test.sh with TEST=touch-test.mjs.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
const [siteUrl, symFile] = process.argv.slice(2);
const { chromium } = createRequire(path.join(process.env.PLAYWRIGHT_DIR || process.cwd(), "package.json"))("playwright");
const sym = Object.fromEntries(fs.readFileSync(symFile, "utf8").split("\n").map((l) => /^[0-9a-f]+:([0-9a-f]{4}) (\S+)$/i.exec(l)).filter(Boolean).map((m) => [m[2], parseInt(m[1], 16)]));
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox", "--autoplay-policy=no-user-gesture-required"] });
let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };
const sleep = (s) => new Promise((r) => setTimeout(r, s * 1000));
for (const mode of ["follow", "arrows", "drag"]) {
  const context = await browser.newContext({ viewport: { width: 375, height: 629 }, hasTouch: true, isMobile: true });
  const page = await context.newPage(), cdp = await context.newCDPSession(page), name = mode;
  page.on("pageerror", (err) => check("no error in the page", false, String(err)));
  const url = new URL(siteUrl + (process.env.QUERY || "")); if (mode === "arrows") url.searchParams.set("steer", mode);   // (the others as a player gets them)
  await page.goto(url.href); await page.waitForFunction(() => window.__gb, null, { timeout: 30000 }); await sleep(0.8);
  const rd = (n, off = 0) => page.evaluate((a) => window.__gb.m._emulator_read_mem(window.__gb.e, a), sym[n] + off);
  const s16 = async (n, off = 0) => ((await rd(n, off) | await rd(n, off + 1) << 8) << 16 >> 16) / 256;
  const box = (q) => page.evaluate((q) => { const b = document.querySelector(q).getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; }, q);
  const S = await box("#stick"), G = await box("#gas"), at = (fx, fy = 0.5) => ({ x: S[0] + S[2] * fx, y: S[1] + S[3] * fy, id: 1 }), gas = { x: G[0] + G[2] / 2, y: G[1] + G[3] / 2, id: 2 };
  const touch = (type, ...touchPoints) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints });
  const steering = () => page.evaluate(() => ["follow", "arrows", "drag"].filter((k) => document.body.classList.contains("steer-" + k)).join());
  if (mode === "follow") {
    const bar = await page.evaluate(() => [...document.querySelectorAll("#top button")].filter((b) => b.offsetParent).map((b) => [b.innerText.trim() || b.getAttribute("aria-label"), b.offsetTop, b.scrollWidth <= b.clientWidth]));
    check("the bar: SEL START HELP MULTI SKIN and the thumb pad's arrows, on one line, none cut off", bar.map((b) => b[0]).join(" ") === "SEL START HELP MULTI SKIN Thumb pad" && new Set(bar.map((b) => b[1])).size === 1 && bar.every((b) => b[2]), bar.map((b) => b[0]));
    check("no line of text under it, and nothing scrolls", await page.evaluate(() => !document.getElementById("msg").offsetParent && document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight));
    check("the car follows the thumb unless the player picks otherwise", await steering() === "follow");
  } else if (mode === "drag") {
    await page.tap("#padBtn"); check("the four-way arrow: the plain pad", await steering() === "drag");
    await page.reload(); await page.waitForFunction(() => window.__gb, null, { timeout: 30000 }); await sleep(0.8);
    check("  ... remembered when the page is opened again", await steering() === "drag");
    await page.tap("#padBtn"); const back = await steering(); await page.tap("#padBtn"); check("  ... and pressed again, the road", back === "follow" && await steering() === "drag");
  }
  // the menu: a drag moves the cursor, a drag across changes the line, whichever the steering
  const row = await rd("wMenuRow");
  await touch("touchStart", at(0.5)); await touch("touchMove", { ...at(0.5), y: at(0.5).y + 40 }); await sleep(0.2); await touch("touchEnd"); await sleep(0.3);
  check(`${name}: menu, a drag down moves the cursor one line`, await rd("wMenuRow") === row + 1 && await rd("wInMenu") === 1);
  await touch("touchStart", at(0.5)); await touch("touchMove", { ...at(0.5), y: at(0.5).y - 40 }); await sleep(0.2); await touch("touchEnd"); await sleep(0.3);
  await touch("touchStart", gas); await sleep(0.2); await touch("touchEnd"); await sleep(1.2);
  for (let i = 0; i < 100 && await rd("wState") !== 0; i++) await sleep(0.1);
  check(`${name}: GAS starts a race`, await rd("wInMenu") === 0 && await rd("wState") === 0);
  await touch("touchStart", gas); await sleep(1);
  const keys = async () => { await sleep(0.08); const n = [0, 0, 0, 0]; for (let i = 0; i < 12; i++) { const k = await rd("hKeys"); [16, 32, 64, 128].forEach((b, j) => { if (k & b) n[j]++; }); await sleep(0.02); } return n; };   // right, left, up, down
  if (mode === "arrows") {
    await touch("touchMove", gas); await touch("touchStart", gas, at(0.2)); const l = await keys();
    await touch("touchMove", gas, at(0.8)); const rr = await keys();
    await touch("touchMove", gas, at(0.8, 0.02)); const u = await keys(); await touch("touchMove", gas, at(0.8, 0.98)); const d = await keys();
    await page.screenshot({ path: `${process.env.SHOT_DIR || "."}/touch-arrows-held.png` }); await touch("touchEnd"); await sleep(0.15); const none = await keys();
    check("arrows: the left half is left, held", l[1] >= 11 && l[0] === 0, l); check("arrows: slid over, right, held", rr[0] >= 11 && rr[1] === 0, rr);
    check("arrows: a thumb that wanders up or down neither boosts nor brakes", u[2] + u[3] + d[2] + d[3] === 0, [u, d]); check("arrows: let go, nothing", none.every((v) => v === 0), none);
  } else if (mode === "follow") {
    const got = [];
    for (const f of [0.5, 0.25, 0.75, 0.5]) { await touch(got.length ? "touchMove" : "touchStart", gas, at(f)); await sleep(1.3); got.push([Math.round((f - 0.5) * 2 / 0.8 * 34), Math.round(await s16("wA"))]); }
    check("follow: the car goes where the thumb is across the road [asked, is]", got.every(([w, a]) => Math.abs(w - a) <= 9), got);
    await touch("touchMove", gas, at(0.75)); await sleep(0.3); const car = await box("#laneCar");
    check("follow: the ship on the pad is under the thumb", Math.abs(car[0] + car[2] / 2 - at(0.75).x) < 4, [car[0] + car[2] / 2, at(0.75).x]);
    await page.screenshot({ path: `${process.env.SHOT_DIR || "."}/touch-follow-held.png` });
    await touch("touchMove", gas, at(0.5, 0.02)); const u = await keys(); check("follow: a thumb that wanders up does not boost", u[2] + u[3] === 0, u);
    await touch("touchMove", gas, at(0.5)); const hp = await rd("wHealth"), lap = await rd("wLap"); let n = 0; while (await rd("wLap") === lap && await rd("wState") === 0 && n++ < 700) await sleep(0.1);
    check("follow: the thumb still in the middle, GAS held: a whole lap", await rd("wLap") === lap + 1, { seconds: n / 10, energy: [hp, await rd("wHealth")] });
  } else {
    await touch("touchStart", gas, at(0.5)); await touch("touchMove", gas, { ...at(0.5), x: at(0.5).x + 59 }); const k = await keys(); check("drag: over to the right is right", k[0] > 8 && k[1] === 0, k);
  }
  await page.screenshot({ path: `${process.env.SHOT_DIR || "."}/touch-${mode || "drag"}.png` });
  if (mode !== "arrows") await touch("touchEnd");
  await context.close();
}
await browser.close(); console.log(failures ? `${failures} FAILED` : "all ok"); process.exit(failures ? 1 : 0);
