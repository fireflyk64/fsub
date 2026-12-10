// The original Game Boy's build: how long each picture's work takes, from the main loop's go to
// its wait (wall cycles, the interrupts in them), by how many steps of the game it had.
// usage: [TRACK=n] node tools/dur-dmg.cjs FRAMES DRIVER    (auto, weave, wall, rand)
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
(async () => {
  const frames = +(process.argv[2] || 1200), mode = process.argv[3] || 'weave';
  const sym = {};
  for (const l of fs.readFileSync(path.join(root, 'build/dmg/fsub2.sym'), 'utf8').split('\n')) { const m = /^[0-9a-f]+:([0-9a-f]+) (\S+)/i.exec(l); if (m) sym[m[2]] = parseInt(m[1], 16); }
  const rom = fs.readFileSync(path.join(root, 'build/dmg/fsub2.gb')), wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const p = m._malloc(rom.length); m.HEAPU8.set(rom, p);
  const e = m._emulator_new_simple(p, rom.length, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const wram = m._emulator_get_wram_ptr(e), hram = m._emulator_get_hram_ptr(e);
  const rw = (a) => m.HEAPU8[wram + a - 0xC000] | (m.HEAPU8[wram + a + 1 - 0xC000] << 8);
  const hb = (a) => m.HEAPU8[hram + a - 0xFF80];
  const frame1 = () => { for (;;) { if (m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4) & 1) break; } };
  for (let i = 0; i < 8; i++) frame1();
  m.HEAPU8[wram + sym.wTrack - 0xC000] = +(process.env.TRACK || 0); m.HEAPU8[wram + sym.wLevel - 0xC000] = +(process.env.LEVEL || 3);
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1(); m._set_joyp_start(e, 0);
  let f = 0, rng = 12345, mood = 0, idle = hb(sym.hIdle), t0 = 0; const durs = [], steps = [];
  while (f < frames) {
    const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 16);
    const i = hb(sym.hIdle), t = m._emulator_get_ticks_f64(e);
    if (i !== idle) { if (!i) { t0 = t; } else if (f > 240) { durs.push((t - t0) / 4); steps.push(hb(sym.hStepsN));
      if (process.env.LATE && (t - t0) / 4 > +process.env.LATE) console.log(`  frame ${f}: ${(t - t0) / 4 | 0} cycles, ${hb(sym.hStepsN)} steps, chunk ${m.HEAPU8[wram + sym.wS + 2 - 0xC000]}+${m.HEAPU8[wram + sym.wS + 1 - 0xC000]} theta ${((rw(sym.wTheta + 1) << 16 >> 16) / 256).toFixed(1)} a ${((rw(sym.wA) << 16 >> 16) / 256).toFixed(1)} v ${(rw(sym.wSpeed) / 256).toFixed(2)} ice ${sym.wIce ? m.HEAPU8[wram + sym.wIce - 0xC000] : '-'} fade ${m.HEAPU8[wram + sym.wFadeLeft - 0xC000]}`); } idle = i; }
    if (ev & 1) {
      f++;
      m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      const h = { B: 1, A: 0, L: 0, R: 0 };
      if (mode === 'auto') { const want = Math.max(-12, Math.min(12, -a * 0.35)); if (th < want - 0.6) h.R = 1; if (th > want + 0.6) h.L = 1; }
      if (mode === 'weave') h[(f >> 5) & 1 ? 'L' : 'R'] = 1;
      if (mode === 'wall') h[(f >> 8) & 1 ? 'L' : 'R'] = 1;
      if (mode === 'rand') { rng = (rng * 1103515245 + 12345) >>> 0; if (f % 12 === 0) mood = (rng >>> 16) % 5; h.B = mood !== 4; h.A = mood === 4; h.L = mood === 1; h.R = mood === 2; }
      m._set_joyp_B(e, h.B ? 1 : 0); m._set_joyp_A(e, h.A ? 1 : 0); m._set_joyp_left(e, h.L ? 1 : 0); m._set_joyp_right(e, h.R ? 1 : 0);
    }
  }
  const by = {};
  durs.forEach((d, i) => { (by[steps[i]] = by[steps[i]] || []).push(d); });
  for (const k of Object.keys(by)) { const a = by[k].sort((x, y) => x - y); const q = (p) => a[Math.min(a.length - 1, Math.floor(p * a.length))];
    console.log(`${mode} steps ${k}: ${a.length} pictures; wall cycles from go to done: min ${q(0)|0} median ${q(.5)|0} 90% ${q(.9)|0} 99% ${q(.99)|0} max ${a[a.length-1]|0}  (two frames = 35112 less the wait's start)`); }
})();
