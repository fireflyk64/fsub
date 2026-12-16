// Two fsub2 Game Boys linked through web/link.js over a simulated network
// (delay, jitter, lost and reordered best-effort messages), in Node.  fsub's own
// test (fsub1/tools/netlink-test.mjs) made over for fsub2's menu and memory.
//
//   node tools/netlink-test.mjs [rom] [web-dir]     (defaults: build/fsub2.gb, web/)
//
// Checks: a call is taken and the Game Boys stay linked through a race; the one
// that called picks the track; four racers on each screen (each player and one
// rival each); starting the race again on one starts it on both, once; one
// player leaving drops the link on both sides; both calling at once still links
// them; the page's own Start press links two waiting players; heads-up (RIVALS
// NONE) is the caller's choice and shows just the two players.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const ROM = process.argv[2] || path.join(here, "..", "build", "fsub2.gb");
const WEB = process.argv[3] || path.join(here, "..", "web");
const { Cable, EV_SERIAL } = await import(path.join(WEB, "link.js"));
vm.runInThisContext(fs.readFileSync(path.join(WEB, "binjgb.js"), "utf8"));
const wasm = fs.readFileSync(path.join(WEB, "binjgb.wasm"));

const sym = Object.fromEntries(fs.readFileSync(ROM.replace(/\.gbc?$/, ".sym"), "utf8").split("\n")
  .map((l) => /^[0-9a-f]+:([0-9a-f]{4}) (\S+)$/i.exec(l)).filter(Boolean).map((m) => [m[2], parseInt(m[1], 16)]));
const FRAME = 70224, MS = 4194304 / 1000, SLICE = 12288;
const LATENCY = Number(process.env.LATENCY || 60), JITTER = Number(process.env.JITTER || 25), LOSS = Number(process.env.LOSS || 0.03);
const R_SIZE = 16, R_LO = 1, R_HI = 2, R_LAPS = 11, R_FLAG = 15, RF_PARKED = 0x40, STATE_COUNT = 1, STATE_DONE = 2;

let failures = 0;
const check = (what, ok, detail) => { if (!ok) failures++; console.log(`${ok ? "ok  " : "FAIL"} ${what}${detail === undefined ? "" : ": " + JSON.stringify(detail)}`); };

// A deterministic random for the network.
let seed = 12345;
const rand = () => ((seed = (seed * 1103515245 + 12345) >>> 0) / 4294967296);

let clockMs = 0;   // shared wall clock: both Game Boys run in step with it
const wire = [];   // { at, to, data }
async function gameBoy(name) {
  const m = await globalThis.Binjgb({ instantiateWasm: (info, cb) => { WebAssembly.instantiate(wasm, info).then((r) => cb(r.instance)); return {}; }, print: () => {}, printErr: () => {} });
  const rom = fs.readFileSync(ROM);
  const size = (rom.length + 0x7fff) & ~0x7fff, p = m._malloc(size);
  new Uint8Array(m.HEAP8.buffer, p, size).fill(0).set(rom);
  const e = m._emulator_new_simple(p, size, 44100, 4096, 2);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const gb = { name, m, e, log: [], rd: (a) => m._emulator_read_mem(e, a), wr: (a, v) => m._emulator_write_mem(e, a, v), key: (k, v) => m["_set_joyp_" + k](e, v ? 1 : 0) };
  let lastSeq = 0;
  gb.cable = new Cable({
    m, e, now: () => clockMs, log: (l) => gb.log.push(`${clockMs.toFixed(0)} ${l}`),
    send: (data, reliable) => {
      if (!reliable && rand() < LOSS) return;
      // Reliable messages keep their order; best-effort ones may overtake each other.
      let at = clockMs + LATENCY + rand() * JITTER;
      if (reliable) { at = Math.max(at, lastSeq); lastSeq = at; }
      wire.push({ at, to: name === "A" ? "B" : "A", data: data.slice() });
    },
  });
  return gb;
}
const A = await gameBoy("A"), B = await gameBoy("B");
const gbs = { A, B };

const H = (gb, s) => gb.rd(sym[s]);
const signed = (v) => (v << 24) >> 24;
let frame = 0, driving = false;
function run(frames, each) {
  for (let i = 0; i < frames; i++, frame++) {
    for (const gb of [A, B]) {
      const end = (frame + 1) * FRAME;
      for (;;) {
        const t = gb.m._emulator_get_ticks_f64(gb.e);
        if (t >= end) break;
        const ev = gb.m._emulator_run_until_f64(gb.e, gb.cable.plugged ? Math.min(end, t + SLICE) : end);
        if (ev & EV_SERIAL) gb.cable.serial();
        if (ev & 4) gb.cable.tick();
      }
    }
    clockMs = (frame + 1) * FRAME / MS;
    if (driving) for (const gb of [A, B]) if (!H(gb, "wInMenu")) {   // on the gas, heading for the middle
      const a = ((gb.rd(sym.wA) | gb.rd(sym.wA + 1) << 8) << 16 >> 16) / 256;       // (as tools/run.cjs's drivers
      const th = ((gb.rd(sym.wTheta + 1) | gb.rd(sym.wTheta + 2) << 8) << 16 >> 16) / 256;   // steer); no
      const want = Math.max(-12, Math.min(12, -a * 0.35));                         // wrecks: this is
      gb.key("right", th < want - 0.6); gb.key("left", th > want + 0.6);           // about the link
      gb.wr(sym.wHealth, 64); }
    const due = wire.filter((w) => w.at <= clockMs).sort((a, b) => a.at - b.at);
    for (const w of due) { wire.splice(wire.indexOf(w), 1); gbs[w.to].cable.receive(w.data); }
    if (each) each();
  }
}
// SHOTS=dir: the two screens at a few moments, as raw 160x144 RGBA (tools/shots.py-style: see below)
const shot = (name) => { if (!process.env.SHOTS) return; for (const gb of [A, B]) {
  const fb = new Uint8Array(gb.m.HEAP8.buffer, gb.m._get_frame_buffer_ptr(gb.e), gb.m._get_frame_buffer_size(gb.e));
  fs.writeFileSync(path.join(process.env.SHOTS, `${name}-${gb.name}.rgba`), Buffer.from(fb)); } };
const tap = (gb, k, n = 3) => { gb.key(k, 1); run(n); gb.key(k, 0); run(n); };
const linked = () => [H(A, "wLinked"), H(B, "wLinked")];
// Where a Game Boy's car is, as its packets give it: laps done * 16384 + s.
const pos = (gb) => (((H(gb, "wLap") - 1 - H(gb, "wLapDebt")) & 3) << 14) | ((gb.rd(sym.wS + 2) & 63) << 8) | gb.rd(sym.wS + 1);
const remotePos = (gb) => { const r = sym.wRemote; return gb.rd(r + 1) | gb.rd(r + 2) << 7 | (gb.rd(r + 3) & 3) << 14; };
const near = (a, b, d) => { const x = Math.abs(a - b) & 0xffff; return Math.min(x, 0x10000 - x) < d; };
// The other cars on this Game Boy's road (a parked record is nobody).
const carsShown = (gb) => { let n = 0; for (let i = 0; i < 7; i++) if (!(gb.rd(sym.wRivals + i * R_SIZE + R_FLAG) & RF_PARKED)) n++; return n; };
const autoRun = (frames) => {   // as web/index.html does when cable.autoCall() says so
  const presses = { A: 0, B: 0 };
  run(frames, () => { for (const gb of [A, B]) {
    if (gb.autoLeft) { if (--gb.autoLeft === 0) gb.key("start", 0); }
    else if (gb.cable.autoCall()) { gb.key("start", 1); gb.autoLeft = 6; presses[gb.name]++; }
  } });
  return presses;
};
const toMenu = (gb) => { gb.key("select", 1); gb.key("start", 1); run(4); gb.key("select", 0); gb.key("start", 0); };

run(240);
// Both pick LINK (and A the third track); then Start brings up the race screen ("2P").
for (const gb of [A, B]) { tap(gb, "down"); tap(gb, "down"); tap(gb, "down"); tap(gb, "right"); tap(gb, "right"); }   // (TRACK, CAR, RIVALS, MODE)
tap(A, "up"); tap(A, "up"); tap(A, "up"); tap(A, "right"); tap(A, "right");
tap(A, "down"); tap(A, "right");                        // A flies the HORNET (car 1), B the BISON (2)
tap(B, "up"); tap(B, "up"); tap(B, "right"); tap(B, "right");
check("menu: A the HORNET, B the BISON", H(A, "wCar") === 1 && H(B, "wCar") === 2, [H(A, "wCar"), H(B, "wCar")]);
check("menu: both in link mode, A on track 2", H(A, "wMode") === 2 && H(B, "wMode") === 2 && H(A, "wTrack") === 2 && H(B, "wTrack") === 0, [H(A, "wMode"), H(B, "wMode"), H(A, "wTrack"), H(B, "wTrack")]);
A.cable.plug(true); B.cable.plug(false);
tap(A, "start"); tap(B, "start"); run(90);
check("race screens up, waiting (2P), nobody linked", H(A, "wInMenu") === 0 && H(B, "wInMenu") === 0 && linked().join() === "0,0", linked());
check("waiting alone: nobody else on the road", carsShown(A) === 0 && carsShown(B) === 0, [carsShown(A), carsShown(B)]);
check("each page sees the other listening", A.cable.peer.listening && B.cable.peer.listening, [A.cable.peer, B.cable.peer]);

// A calls.
tap(A, "start", 2); run(30);
check("A's call taken: A clocks, B answers", linked().join() === "1,2" && A.cable.state === "master" && B.cable.state === "slave", [linked(), A.cable.state, B.cable.state]);
run(60);
check("B follows the caller's track", H(B, "wTrack") === 2, H(B, "wTrack"));
if (sym.wRivHull) {   // (the Color: each player and their own rival in that player's hull, on both screens)
  const hulls = (gb) => [0, 1, 2].map((r) => gb.rd(sym.wRivHull + r) / 4);
  check("hulls: on A's screen its rival a HORNET, B and B's rival BISONs; on B's the other way round",
    hulls(A).join() === "1,2,2" && hulls(B).join() === "2,1,1", [hulls(A), hulls(B)]);
}
shot("grid");
if (process.env.DUMP) for (const gb of [A, B]) console.log(gb.name, "grid: rec(frac,lo,hi,a,d,x,laps,flag)", [0, 1, 2].map((r) => [0, 1, 2, 5, 9, 10, 11, 15].map((o) => gb.rd(sym.wRivals + r * 16 + o)).join(",")).join(" | "), "wA", signed(gb.rd(sym.wA + 1)), "state", H(gb, "wState"), "\n   oam", [...Array(12).keys()].map((i) => [0, 1, 2, 3].map((o) => gb.rd(sym.wOam + i * 4 + o)).join(",")).join(" "), "used", H(gb, "wOamUsed"));
check("side by side on the grid: A left, B right", signed(A.rd(sym.wA + 1)) < 0 && signed(B.rd(sym.wA + 1)) > 0, [signed(A.rd(sym.wA + 1)), signed(B.rd(sym.wA + 1))]);

// Race 20 s, both on the gas; watch the link and the other car.
let worstStale = 0, drops = 0, prev = linked().join(), packets = [0, 0], lastRemote = [-1, -1];
const seenA = new Set(), seenB = new Set();
let farA = 0, farB = 0;
const glide = [{ n: 0, jerks: 0 }, { n: 0, jerks: 0 }];
const driven = { A: [H(A, "hDriven"), 0], B: [H(B, "hDriven"), 0] }, loadMax = { A: 0, B: 0 };
A.key("B", 1); B.key("B", 1); driving = true;
const p0 = [A.cable.stats.rx, B.cable.stats.rx], raceFrom = frame;
run(1200, () => {
  worstStale = Math.max(worstStale, H(A, "hLinkStale"), H(B, "hLinkStale"));
  const l = linked().join(); if (l !== prev) { drops++; prev = l; }
  if (frame % 30 === 0) { seenA.add(remotePos(A)); seenB.add(remotePos(B)); }
  for (const [gb, other, k] of [[A, B, 0], [B, A, 1]]) {   // how the other car moves on screen, frame to frame,
    const r = sym.wRivals + 2 * R_SIZE;                      // against how it really moves (a packet's age apart)
    const shown = signed(gb.rd(r + R_HI)) * 256 + gb.rd(r + R_LO) + 0x4000 * signed(gb.rd(r + R_LAPS));
    const truth = ((pos(other) - pos(gb)) << 16) >> 16;
    const at = H(gb, "hDriven"), steps = glide[k].at === undefined ? 1 : (at - glide[k].at) & 255;  // (once a picture: the original Game Boy's
    if (!steps) continue;                                            // build drives two frames for each)
    if (glide[k].last !== undefined) { glide[k].n++; if (Math.abs((shown - glide[k].last) - (truth - glide[k].lastTruth)) > 4 * steps) glide[k].jerks++; }
    glide[k].last = shown; glide[k].lastTruth = truth; glide[k].at = at;
  }
  for (const gb of [A, B]) {   // frames driven (one a frame unless one was dropped), and how late a frame's work ended
    const d = H(gb, "hDriven"), k = driven[gb.name]; k[1] += (d - k[0]) & 255; k[0] = d;
    const l = (H(gb, "hLoad") + 10) % 154; if (l > loadMax[gb.name]) loadMax[gb.name] = l; }
  if ([150, 400, 700].includes(frame - raceFrom)) shot(`race${frame - raceFrom}`);
  if (frame % 10 === 0) {   // (packets are a few frames old: within 2 s of driving)
    if (!near(remotePos(A), pos(B), 300)) farA++;
    if (!near(remotePos(B), pos(A), 300)) farB++;
  }
});
const rate = [(A.cable.stats.rx - p0[0]) / 20, (B.cable.stats.rx - p0[1]) / 20];
check("linked, no frame dropped in 20 s on either", driven.A[1] === 1200 && driven.B[1] === 1200, { driven: [driven.A[1], driven.B[1]], latestEnd: loadMax });
check("linked through 20 s of racing", linked().join() === "1,2" && drops === 0, { linked: linked(), drops });
check("no long gap in good packets (frames)", worstStale < 30, worstStale);
check("packets a second each way, at least 15", rate[0] >= 15 && rate[1] >= 15, rate);
check("the other car glides: its step on screen within 4 units a frame driven of its true step, 97% of pictures",
  glide.every((g) => g.jerks <= g.n * 0.03), glide.map((g) => `${g.jerks}/${g.n}`));
check("each screen's other car moves", seenA.size > 20 && seenB.size > 20, [seenA.size, seenB.size]);
const dump = (gb) => [0, 1, 2].map((r) => [0, 1, 2, 5, 9, 11, 15].map((o) => gb.rd(sym.wRivals + r * R_SIZE + o)).join(",")).join(" | ") + " remote " + [...Array(8).keys()].map((i) => gb.rd(sym.wRemote + i)).join(",");
if (process.env.DUMP) console.log("A", dump(A), "\nB", dump(B), "\nstate/health/boom", ["wState", "wHealth", "wBoom"].map((v) => [H(A, v), H(B, v)]));
check("each screen races three others (the other player, a rival each)", carsShown(A) === 3 && carsShown(B) === 3, [carsShown(A), carsShown(B)]);
check("the other car is where the other Game Boy is (within 300 units)", farA === 0 && farB === 0, { farA, farB, A: [remotePos(A), pos(B)], B: [remotePos(B), pos(A)] });
// Each sees the same two rivals: A's rival (its record 0) is B's record 1, and the other way round.
const rivalAt = (gb, rec) => (pos(gb) + (signed(gb.rd(sym.wRivals + rec * R_SIZE + R_HI)) * 256 + gb.rd(sym.wRivals + rec * R_SIZE + R_LO)) + 0x4000 * signed(gb.rd(sym.wRivals + rec * R_SIZE + R_LAPS))) & 0xffff;
check("A's rival is where B shows it, and B's where A shows it (within 300 units)",
  near(rivalAt(A, 0), rivalAt(B, 1), 300) && near(rivalAt(B, 0), rivalAt(A, 1), 300), [rivalAt(A, 0), rivalAt(B, 1), rivalAt(B, 0), rivalAt(A, 1)]);
const placesA = H(A, "wPlace"), placesB = H(B, "wPlace");
check("places count four racers", placesA >= 1 && placesA <= 4 && placesB >= 1 && placesB <= 4, [placesA, placesB]);
console.log("     packets A->B", A.cable.stats, "B->A", B.cable.stats);

// A's race is over and A starts it again: B starts again with it, once (no ping-pong).
A.wr(sym.wState, STATE_DONE); run(2); tap(A, "start", 2);
let startsA = 0, startsB = 0, wasA = H(A, "wState"), wasB = H(B, "wState");
run(300, () => {
  const a = H(A, "wState"), b = H(B, "wState");
  if (a === STATE_COUNT && wasA !== STATE_COUNT) startsA++;
  if (b === STATE_COUNT && wasB !== STATE_COUNT) startsB++;
  wasA = a; wasB = b;
});
check("A started again and B with it, once each", startsA <= 1 && startsB === 1 && linked().join() === "1,2", { startsA, startsB, linked: linked() });
run(300);
check("still linked and racing 5 s later", linked().join() === "1,2" && H(A, "wState") === 0 && H(B, "wState") === 0, [linked(), H(A, "wState"), H(B, "wState")]);

// B goes back to the menu (Select+Start): the link drops on both.
A.key("B", 0); B.key("B", 0); driving = false; for (const gb of [A, B]) { gb.key("left", 0); gb.key("right", 0); }
toMenu(B);
run(300);
check("B in the menu; both pages dropped the link; A's Game Boy gave up", H(B, "wInMenu") === 1 && A.cable.state === "waiting" && B.cable.state === "waiting" && H(A, "wLinked") === 0, [H(B, "wInMenu"), A.cable.state, B.cable.state, linked()]);
console.log("     " + A.log.slice(-2).join(" | ") + " || " + B.log.slice(-2).join(" | "));

// B comes back; both press Start in the same frame.
tap(B, "start"); run(60);
A.key("start", 1); B.key("start", 1); run(2); A.key("start", 0); B.key("start", 0); run(60);
check("both called at once: one clocks, one answers", ["1,2", "2,1"].includes(linked().join()) && [A.cable.state, B.cable.state].sort().join() === "master,slave", [linked(), A.cable.state, B.cable.state]);
run(300);
check("still linked 5 s later", ["1,2", "2,1"].includes(linked().join()), linked());

// The other page goes away (closed tab): A's side unplugs B... and B's Game Boy is alone.
B.cable.unplug();
run(360);
check("B unplugged: both Game Boys give up the link", linked().join() === "0,0" && A.cable.state === "waiting", [linked(), A.cable.state]);

// Paired again while both Game Boys wait (2P): the lower seat's page presses Start for
// its player (as web/index.html does when cable.autoCall() says so); nobody else does.
A.cable.unplug(); A.cable.plug(true); B.cable.plug(false);
run(10);
check("both waiting again (2P), nobody linked", linked().join() === "0,0" && A.cable.listening() && B.cable.listening(), [linked()]);
let presses = autoRun(180);
check("linked with no player pressing Start: the lower seat's page called", linked().join() === "1,2" && presses.A >= 1 && presses.B === 0, [linked(), presses]);

// The page sets MODE to LINK in the menu once paired (web/index.html): the menu shows it.
toMenu(A); run(30);
A.wr(sym.wMode, 0); A.wr(sym.wMenuDirty, 1); run(10);
check("menu: the page's MODE write is taken and shown", H(A, "wMenuDirty") === 0 && H(A, "wMode") === 0, [H(A, "wMenuDirty"), H(A, "wMode")]);
A.wr(sym.wMode, 2); A.wr(sym.wMenuDirty, 1); run(10);

// Heads-up: back to the menu, A sets RIVALS to NONE; B keeps NORMAL and follows A's.
toMenu(B);
run(60);
tap(A, "down"); tap(A, "down"); for (let i = 0; i < 2; i++) tap(A, "left");   // (from the TRACK line: RIVALS, then down to NONE)
check("A's menu: RIVALS NONE, B's EASY", H(A, "wLevel") === 0 && H(B, "wLevel") === 2, [H(A, "wLevel"), H(B, "wLevel")]);
tap(A, "start"); tap(B, "start");
presses = autoRun(240);
check("heads-up: linked, and B took A's RIVALS NONE", linked().join() === "1,2" && H(B, "wLevel") === 0, [linked(), H(B, "wLevel"), presses]);
// (A sets off 3 s before B, so that the order is plain.)
driving = true; A.key("B", 1); run(180); B.key("B", 1); run(300);
const places = new Set();
run(600, () => { if (frame % 15 === 0) places.add(`${H(A, "wPlace")}${H(B, "wPlace")}`); });
A.key("B", 0); B.key("B", 0);
if (process.env.DUMP) console.log("A", dump(A), "\nB", dump(B), "\nstate/health/boom", ["wState", "wHealth", "wBoom"].map((v) => [H(A, v), H(B, v)]));
check("heads-up: each screen shows just the other player", carsShown(A) === 1 && carsShown(B) === 1, [carsShown(A), carsShown(B)]);
check("heads-up: A 1st and B 2nd on both screens", [...places].every((p) => p === "12"), [...places]);
check("heads-up: still linked after 15 s", linked().join() === "1,2", linked());

// More than half a lap apart (40 of the lap's 64 chunks): the one ahead once hung, bringing
// the other's distance round into the lap for ever (LinkApply's .put).
A.key("B", 1); B.key("B", 1);
const chunk = (gb) => gb.rd(sym.wS + 2) & 63;
for (let i = 0; i < 3000 && chunk(B) >= 24 && chunk(B) < 40; i++) run(1);
A.wr(sym.wS + 2, chunk(B) < 24 ? chunk(B) + 40 : chunk(B) - 40);
let ticksA = 0, ticksB = 0, wasFA = H(A, "hFrame"), wasFB = H(B, "hFrame");
run(240, () => { if (H(A, "hFrame") !== wasFA) { ticksA++; wasFA = H(A, "hFrame"); } if (H(B, "hFrame") !== wasFB) { ticksB++; wasFB = H(B, "hFrame"); } });
A.key("B", 0); B.key("B", 0);
check("more than half a lap apart: both Game Boys keep running, linked", ticksA > 100 && ticksB > 100 && linked().join() === "1,2", { ticksA, ticksB, linked: linked() });

console.log(failures ? `${failures} FAILED` : "all ok");
process.exit(failures ? 1 : 0);
