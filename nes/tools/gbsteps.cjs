// A trace of the Game Boy game by step of its logic, for the car's port (src/drive.s) to be
// checked alone: as gbtrace.cjs (the same build, drivers and menu lines: see there), but all
// its RAM is written out twice for every step, just before Drive and just after it.  A
// picture's two or three steps come one after the other within a frame, so the state between
// them (what the rivals and the things on the road did to the car before the next step) is
// not in gbtrace's frames; here it is.
// usage: node gbsteps.cjs FRAMES SCRIPT OUT.steps
//   env: as gbtrace.cjs (GBDIR, BINJGB, TRACK CAR LEVEL MODE ENGINE COLOUR, MORTAL, POKE)
//   OUT.steps: a line of JSON, then for each step 4 + 2 x (128 + 8192) bytes: the frame it
//        was in (2 bytes), which step of its picture (0..), 0; HRAM $FF80.. and work RAM
//        $C000..$DFFF before Drive (hKeys and hNewKeys not yet read for a picture's first
//        step: they are right in the second half); the same after Drive (before the other
//        modules' turn).
const fs = require('fs');
const os = require('os');
const path = require('path');
const GBDIR = process.env.GBDIR || path.join(os.homedir(), 'dev/fsub/fsub2');
const BINJGB = process.env.BINJGB || path.join(os.homedir(), 'dev/binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));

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
  const out = process.argv[4] || 'gb.steps';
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
  const wram = m._emulator_get_wram_ptr(e);
  const hram = m._emulator_get_hram_ptr(e);
  const rb = (a) => (a >= 0xFF80 ? m.HEAPU8[hram + a - 0xFF80] : m.HEAPU8[wram + a - 0xC000]);
  const rw = (a) => rb(a) | (rb(a + 1) << 8);
  const hIdle = hram + sym.hIdle - 0xFF80, hDriven = hram + sym.hDriven - 0xFF80, hSteps = hram + sym.hSteps - 0xFF80;
  const HALF = 128 + 8192;
  const rec = Buffer.alloc(4 + 2 * HALF);
  let fd = -1, f = 0, calls = 0, open = false, started = false;
  const snap = (at) => {
    rec.set(m.HEAPU8.subarray(hram, hram + 128), at);
    rec.set(m.HEAPU8.subarray(wram, wram + 8192), at + 128);
  };
  // The emulator is run an instruction at a time and three bytes watched: the main loop clears
  // hIdle when the picture's steps are about to begin (the screen's and the keys' business
  // still to come, nothing of the game's), counts hDriven up straight after Drive's return,
  // and counts hSteps down at the end of a step, the next one's Drive following at once.
  let wasIdle = 0, wasDriven = 0, wasSteps = 0;
  const frame1 = () => {
    for (;;) {
      const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 1);
      if (ev & 16) throw new Error('invalid opcode');
      const idle = m.HEAPU8[hIdle], driven = m.HEAPU8[hDriven], steps = m.HEAPU8[hSteps];
      if (fd >= 0) {
        if ((wasIdle && !idle) || (!idle && steps && steps < wasSteps)) {
          rec[0] = f & 255; rec[1] = f >> 8;
          rec[2] = rb(sym.hStepsN) - steps; rec[3] = 0;
          snap(4);
          if (!driven) started = true;              // (the race Start began: its first step)
          open = started;
        } else if (driven !== wasDriven && open) {
          snap(4 + HALF);
          rec[4 + HALF + sym.hDriven - 0xFF80] = wasDriven;       // (as Drive itself left it)
          fs.writeSync(fd, rec);
          open = false;
          calls++;
        }
      }
      wasIdle = idle; wasDriven = driven; wasSteps = steps;
      if (ev & 1) break;
    }
  };
  for (let i = 0; i < 8; i++) frame1();
  const menu = {};
  { const at = sym.wTrack - 0xC000;
    const set = (i, name, dflt) => { menu[name] = +(process.env[name] || dflt); m.HEAPU8[wram + at + i] = menu[name]; };
    set(0, 'TRACK', 0); set(1, 'CAR', 0); set(2, 'LEVEL', 3); set(3, 'MODE', 0); set(4, 'ENGINE', 0); set(5, 'COLOUR', 0); }
  fd = fs.openSync(out, 'w');                       // (before Start: from the race's very first step)
  fs.writeSync(fd, JSON.stringify({ frames, script: process.argv[3] || '', menu, mortal: !!process.env.MORTAL,
                                    rom: path.join(GBDIR, 'build/dmg/fsub2.gb') }) + '\n');
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1();
  m._set_joyp_start(e, 0);
  let rng = 12345, mood = 0;
  for (f = 0; f < frames; f++) {                    // (the drivers: as gbtrace.cjs)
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
    if (on('boost')) held.U = (f % 30) === 0;
    for (const k of Object.keys(setters)) setters[k](e, held[k] ? 1 : 0);
    for (const pk of (process.env.POKE || '').split(',').filter(Boolean)) {
      const mm = /^(\w+)(?:\+(\d+))?=(\d+)@(\d+)$/.exec(pk);
      if (mm && +mm[4] === f) m.HEAPU8[wram + sym[mm[1]] + +(mm[2] || 0) - 0xC000] = +mm[3];
    }
    if (!process.env.MORTAL) m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
    frame1();
  }
  fs.closeSync(fd);
  console.log(`gbsteps: ${frames} frames, ${calls} steps -> ${out}; s=${((rb(sym.wS) | rb(sym.wS + 1) << 8 | rb(sym.wS + 2) << 16) / 256).toFixed(1)} ` +
              `speed=${(rw(sym.wSpeed) / 256).toFixed(2)} lap ${rb(sym.wLap)} state ${rb(sym.wState)}`);
})().catch((err) => { console.error(err); process.exit(1); });
