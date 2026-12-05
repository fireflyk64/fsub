// Where the heaviest frames go, by part of the frame (needs a ROM built with rgbasm -D PROF).
// usage: [TRACK=n] node tools/phases.cjs FRAMES DRIVER   (drivers as tools/profmax.cjs)
const fs = require('fs'), path = require('path');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
const NAMES = ['idle', 'bar/map', 'keys', 'drive', 'rules', 'move rivals', 'objects', 'road (chains)', 'place rivals', 'finalize', 'palettes', 'car sound', 'music'];
(async () => {
  const root = path.join(__dirname, '..');
  const frames = +(process.argv[2] || 1200), mode = process.argv[3] || 'weave';
  const sym = {};
  for (const l of fs.readFileSync(path.join(root, 'build/fsub2.sym'), 'utf8').split('\n')) { const m = /^[0-9a-f]+:([0-9a-f]+) (\S+)/i.exec(l); if (m) sym[m[2]] = parseInt(m[1], 16); }
  const rom = fs.readFileSync(path.join(root, 'build/fsub2.gb')), wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const p = m._malloc(rom.length); m.HEAPU8.set(rom, p);
  const e = m._emulator_new_simple(p, rom.length, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const wram = m._emulator_get_wram_ptr(e), hram = m._emulator_get_hram_ptr(e);
  const rw = (a) => m.HEAPU8[wram + a - 0xC000] | (m.HEAPU8[wram + a + 1 - 0xC000] << 8);
  const frame1 = () => { for (;;) { if (m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4) & 1) break; } };
  for (let i = 0; i < 8; i++) frame1();
  m.HEAPU8[wram + sym.wTrack - 0xC000] = +(process.env.TRACK || 0); m.HEAPU8[wram + sym.wLevel - 0xC000] = 3;
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1(); m._set_joyp_start(e, 0);
  const STEP = 19; let f = 0, cur = new Array(15).fill(0), rng = 12345, mood = 0; const all = [];
  while (f < frames) {
    const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + STEP);
    const pc = m._emulator_get_PC(e);
    const isr = pc >= 0x40 && pc < 0xA0 ? 13 : (pc >= sym.VBlankISR && pc < sym.Start) || (pc >= 0xFF80) ? 14 : -1;
    cur[isr >= 0 ? isr : m.HEAPU8[hram + sym.hPhase - 0xFF80]]++;
    if (ev & 1) {
      all.push(cur); cur = new Array(15).fill(0); f++;
      m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
      const a = (rw(sym.wA) << 16 >> 16) / 256;
      const h = { B: 1, A: 0, L: 0, R: 0 };
      if (mode === 'weave') h[(f >> 5) & 1 ? 'L' : 'R'] = 1;
      if (mode === 'wall') h[(f >> 8) & 1 ? 'L' : 'R'] = 1;
      if (mode === 'rand') { rng = (rng * 1103515245 + 12345) >>> 0; if (f % 12 === 0) mood = (rng >>> 16) % 5; h.B = mood !== 4; h.A = mood === 4; h.L = mood === 1; h.R = mood === 2; }
      m._set_joyp_B(e, h.B ? 1 : 0); m._set_joyp_A(e, h.A ? 1 : 0); m._set_joyp_left(e, h.L ? 1 : 0); m._set_joyp_right(e, h.R ? 1 : 0);
    }
  }
  const fr = all.slice(200);
  const cyc = (c, i) => c[i] * 35112 / c.reduce((x, y) => x + y, 0);
  const busy = (c) => 35112 - cyc(c, 0);
  const top = fr.slice().sort((x, y) => busy(y) - busy(x)).slice(0, Math.max(1, Math.round(fr.length / 100)));
  const names = NAMES.concat(['line interrupt', 'vblank']);
  console.log(`${mode}: busy avg ${Math.round(fr.reduce((x, c) => x + busy(c), 0) / fr.length)}, heaviest 1% ${Math.round(top.reduce((x, c) => x + busy(c), 0) / top.length)} of 35112`);
  console.log('part              avg   heaviest 1%');
  for (let i = 1; i < 15; i++) console.log(names[i].padEnd(15), String(Math.round(fr.reduce((x, c) => x + cyc(c, i), 0) / fr.length)).padStart(6), String(Math.round(top.reduce((x, c) => x + cyc(c, i), 0) / top.length)).padStart(8));
})();
