// A trace of the Game Boy game for the NES port's logic to be checked against: the original
// Game Boy's build (fsub2 `make dmg`: 30 pictures a second, the NES's model) run headless in
// binjgb with a scripted driver, all its RAM written out after every frame.
// usage: node gbtrace.cjs FRAMES SCRIPT OUT.trace
//   SCRIPT: "B:0-999,R:100-160" (keys A B U D L R S s over frames) or a driver over frames:
//           auto, weave, wall, rand, left, right, racer (as fsub2/tools/run.cjs), e.g.
//           "auto:0-2400"; hitter (drives over every thing on the road: dirt, recharge, pads,
//           barriers), dodger (round them: the other side); brake (A, no throttle: with
//           another driver's steering); boost (Up every 30th frame)
//   env: GBDIR (the fsub2 tree with build/dmg/fsub2.gb and .sym; default ~/dev/fsub/fsub2),
//        BINJGB, TRACK CAR LEVEL MODE ENGINE (the menu's lines), MORTAL=1 (do not top the
//        energy up every frame), POKE=wLap=3@2000 (as run.cjs), NOSE=D|U (held in the air),
//        STEPS=out.steps.gz: the RAM also at four places in every step of the game, gzipped:
//        records of 1 (where: 1 into RaceRules, 2 out of it, 3 into UpdateObjects, 4 out of
//        it) + 4 (the frame being run, little endian; -1 before the trace's first) + 128 + 8192 bytes
//   OUT.trace: a line of JSON (what was run; "pre": hFrame, hDriven, hStepsN, hKeys after each
//        of the three frames Start was held as the race began), then for each frame 1 + 128 + 8192 bytes: the
//        keys held (the Game Boy's hKeys bits), HRAM $FF80.., work RAM $C000..$DFFF.
const fs = require('fs');
const os = require('os');
const path = require('path');
const GBDIR = process.env.GBDIR || path.join(os.homedir(), 'dev/fsub/fsub2');
const BINJGB = process.env.BINJGB || path.join(os.homedir(), 'dev/binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
const zlib = require('zlib');

function symbols(file) {
  const out = {};
  for (const line of fs.readFileSync(file, 'utf8').split('\n')) {
    const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(line);
    if (m) out[m[3]] = parseInt(m[2], 16);
  }
  return out;
}

(async () => {
  const frames = +(process.argv[2] || 600);
  const script = (process.argv[3] || 'auto:0-99999').split(',').filter(Boolean).map((p) => {
    const m = /^([A-Za-z]+):(\d+)-(\d+)$/.exec(p);
    if (!m) throw new Error('bad script item ' + p);
    return { key: m[1], from: +m[2], to: +m[3] };
  });
  const out = process.argv[4] || 'gb.trace';
  const sym = symbols(path.join(GBDIR, 'build/dmg/fsub2.sym'));
  const rom = fs.readFileSync(path.join(GBDIR, 'build/dmg/fsub2.gb'));
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({
    instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; },
  });
  const romPtr = m._malloc(rom.length);
  m.HEAPU8.set(rom, romPtr);
  const e = m._emulator_new_simple(romPtr, rom.length, 44100, 4096, 0);
  if (!e) throw new Error('emulator_new failed');
  const joy = m._joypad_new();
  m._emulator_set_default_joypad_callback(e, joy);
  const setters = { A: m._set_joyp_A, B: m._set_joyp_B, U: m._set_joyp_up, D: m._set_joyp_down,
                    L: m._set_joyp_left, R: m._set_joyp_right, S: m._set_joyp_start, s: m._set_joyp_select };
  const bits = { A: 1, B: 2, s: 4, S: 8, R: 16, L: 32, U: 64, D: 128 };
  const wram = m._emulator_get_wram_ptr(e);
  const hram = m._emulator_get_hram_ptr(e);
  const rb = (a) => (a >= 0xFF80 ? m.HEAPU8[hram + a - 0xFF80] : m.HEAPU8[wram + a - 0xC000]);
  const rw = (a) => rb(a) | (rb(a + 1) << 8);
  // STEPS: stop where the main loop calls RaceRules and UpdateObjects and where they come back
  let stepOut = null, stepFile = null, curFrame = -1, stepping = false;
  const marks = {};
  if (process.env.STEPS) {
    const romb = (a) => rom[a];
    const after = (target) => {                 // the instruction after MainLoop's call of it
      for (let a = sym['MainLoop.step']; a < sym['MainLoop.step'] + 200; a++)
        if (romb(a) === 0xCD && (romb(a + 1) | romb(a + 2) << 8) === target) return a + 3;
      throw new Error('call not found');
    };
    marks[sym.RaceRules] = 1; marks[after(sym.RaceRules)] = 2;
    marks[sym.UpdateObjects] = 3; marks[after(sym.UpdateObjects)] = 4;
    stepOut = zlib.createGzip({ level: 1 });
    stepFile = fs.createWriteStream(process.env.STEPS);
    stepOut.pipe(stepFile);
  }
  const srec = Buffer.alloc(5 + 128 + 8192);
  let want = 1;                                 // (the four come in order; an interrupt taken at
  const frame1 = () => { for (;;) {             // one of them brings the program there twice)
    // (this binjgb has no breakpoints: with STEPS, an instruction at a time)
    const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + (stepping ? 1 : 70224 * 4));
    if (ev & 16) throw new Error('invalid opcode');
    if (stepping) {
      const pc = m._emulator_get_PC(e);
      if (marks[pc] === want && (pc < 0x4000 || m.HEAPU8[hram + sym.hBank - 0xFF80] === 1)) {
        srec[0] = want; srec.writeInt32LE(curFrame, 1);
        srec.set(m.HEAPU8.subarray(hram, hram + 128), 5);
        srec.set(m.HEAPU8.subarray(wram, wram + 8192), 133);
        stepOut.write(Buffer.from(srec));
        want = want % 4 + 1;
      }
    }
    if (ev & 1) break; } };
  for (let i = 0; i < 8; i++) frame1();
  const menu = {};
  { const at = sym.wTrack - 0xC000;
    const set = (i, name, dflt) => { menu[name] = +(process.env[name] || dflt); m.HEAPU8[wram + at + i] = menu[name]; };
    set(0, 'TRACK', 0); set(1, 'CAR', 0); set(2, 'LEVEL', 3); set(3, 'MODE', 0); set(4, 'ENGINE', 0); set(5, 'COLOUR', 0); }
  stepping = !!stepOut;                         // (from the race's very first step: frame -1)
  // (the frames Start is held: what the race's first pictures were made with, for the
  // trace's head: "pre", for each frame hFrame, hDriven, hStepsN, hKeys)
  const pre = [];
  m._set_joyp_start(e, 1);
  for (let i = 0; i < 3; i++) { frame1(); pre.push([rb(sym.hFrame), rb(sym.hDriven), rb(sym.hStepsN), rb(sym.hKeys)]); }
  m._set_joyp_start(e, 0);
  const fd = fs.openSync(out, 'w');
  fs.writeSync(fd, JSON.stringify({ frames, script: process.argv[3] || '', menu, mortal: !!process.env.MORTAL, poke: process.env.POKE || '', nose: process.env.NOSE || '', pre,
                                    rom: path.join(GBDIR, 'build/dmg/fsub2.gb') }) + '\n');
  let rng = 12345, mood = 0, design = null;
  const designThings = () => design || (design = JSON.parse(fs.readFileSync(path.join(GBDIR, 'design/data/tracks.json'))).tracks[menu.TRACK].things);
  const rec = Buffer.alloc(1 + 128 + 8192);
  for (let f = 0; f < frames; f++) {
    const held = {};
    const on = (name) => script.some((s) => s.key === name && f >= s.from && f <= s.to);
    for (const k of Object.keys(setters)) held[k] = on(k);
    const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
    const aim = (target, most, gain) => {
      const want = Math.max(-most, Math.min(most, -(a - target) * gain));
      held.B = true;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
    };
    if (on('auto')) aim(0, 12, 0.35);
    if (on('left')) aim(-34, 12, 0.35);
    if (on('right')) aim(34, 12, 0.35);
    if (on('weave')) { held.B = true; held[(f >> 5) & 1 ? 'L' : 'R'] = true; }
    if (on('wall')) { held.B = true; held[(f >> 8) & 1 ? 'L' : 'R'] = true; }
    if (on('rand')) {
      rng = (rng * 1103515245 + 12345) >>> 0;
      if (f % 12 === 0) mood = (rng >>> 16) % 5;
      held.B = mood !== 4; held.A = mood === 4; held.L = mood === 1; held.R = mood === 2;
    }
    if (on('racer')) {        // (run.cjs's) a competent player: takes boost pads, keeps off dirt and barriers, fires its boosts
      const sU = rb(sym.wS + 1) | (rb(sym.wS + 2) << 8), chunk = sU >> 8, into = sU & 255;
      let target = 0;
      for (let k = 2; k >= 0; k--) {
        const code = designThings()[(chunk + k) & 63];
        if (k === 0 && into > 110) continue;
        if (code === 8) target = -34; else if (code === 9) target = 34;
        else if (code === 6) target = 30; else if (code === 7) target = -30;
        else if (code >= 2 && code <= 5) target = (code - 2) < 2 ? 28 : -28;
      }
      aim(target, 10, 0.3);
      held.U = (f % 30) === 0 && rb(sym.wBoost) === 0 && rb(sym.wCurve) === 0;
    }
    for (const [name, sign] of [['hitter', 1], ['dodger', -1]]) if (on(name)) {
      // by the game's own table (wThings): over the next thing ahead, or past it on the other side
      const sU = rb(sym.wS + 1) | (rb(sym.wS + 2) << 8), chunk = (sU >> 8) & 63, into = sU & 255;
      let target = 0;
      for (let k = 2; k >= 0; k--) {
        const v = rb(sym.wThings + ((chunk + k) & 63));
        if (!v || (k === 0 && into > 100)) continue;
        const at = (v & 7) === 5 ? (((v >> 3) & 3) * 2 - 3) * 11 : (v & 64) ? 0 : (v & 128) ? 34 : -34;
        target = sign > 0 ? at : (at > 0 ? at - 40 : at + 40);
      }
      aim(target, 10, 0.3);
    }
    if (on('brake')) { held.B = false; held.A = true; }
    if (on('boost')) held.U = (f % 30) === 0;
    if (process.env.NOSE && rb(sym.wAir)) held[process.env.NOSE] = true;
    let keys = 0;
    for (const k of Object.keys(setters)) { setters[k](e, held[k] ? 1 : 0); if (held[k]) keys |= bits[k]; }
    for (const pk of (process.env.POKE || '').split(',').filter(Boolean)) {
      const mm = /^(\w+)(?:\+(\d+))?=(\d+)@(\d+)$/.exec(pk);
      if (mm && +mm[4] === f) m.HEAPU8[wram + sym[mm[1]] + +(mm[2] || 0) - 0xC000] = +mm[3];
    }
    if (!process.env.MORTAL) m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
    curFrame = f;
    frame1();
    rec[0] = keys;
    rec.set(m.HEAPU8.subarray(hram, hram + 128), 1);
    rec.set(m.HEAPU8.subarray(wram, wram + 8192), 129);
    fs.writeSync(fd, rec);
  }
  fs.closeSync(fd);
  if (stepOut) await new Promise((res) => { stepFile.on('finish', res); stepOut.end(); });
  console.log(`gbtrace: ${frames} frames -> ${out}; s=${((rb(sym.wS) | rb(sym.wS + 1) << 8 | rb(sym.wS + 2) << 16) / 256).toFixed(1)} ` +
              `speed=${(rw(sym.wSpeed) / 256).toFixed(2)} lap ${rb(sym.wLap)} state ${rb(sym.wState)}`);
})().catch((err) => { console.error(err); process.exit(1); });
