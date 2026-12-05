// The original Game Boy's build: cycles a picture by routine (PC samples against the symbols).
// usage: [TRACK=n] node tools/prof-dmg.cjs FRAMES DRIVER [TOP]
const fs = require('fs'), path = require('path');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
(async () => {
  const root = path.join(__dirname, '..');
  const frames = +(process.argv[2] || 1200), mode = process.argv[3] || 'weave', topN = +(process.argv[4] || 40);
  const sym = {}, labels = [];
  for (const l of fs.readFileSync(path.join(root, 'build/dmg/fsub2.sym'), 'utf8').split('\n')) {
    const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(l); if (!m) continue;
    sym[m[3]] = parseInt(m[2], 16);
    if (!m[3].includes('.') || process.env.LOCAL) labels.push([parseInt(m[1], 16), parseInt(m[2], 16), m[3]]);
  }
  labels.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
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
  const find = (bank, pc) => {
    let best = '?';
    for (const [b, a, n] of labels) { if (b === bank && a <= pc) best = n; else if (b === bank && a > pc) break; }
    return best;
  };
  const STEP = 20; let f = 0, rng = 12345, mood = 0, pic = hb(sym.hFrame), pics = 0; const tot = {};
  while (f < frames) {
    const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + STEP);
    const pc = m._emulator_get_PC(e);
    if (f > 240) {
      let name;
      if (pc >= 0xFF80) name = 'hDma';
      else if (pc >= 0xC000) name = 'RAM:' + find(0, pc);
      else if (pc < 0x4000) name = find(0, pc);
      else name = find(hb(sym.hBank), pc);
      tot[name] = (tot[name] || 0) + 1;
    }
    if (ev & 1) {
      f++;
      if (hb(sym.hFrame) !== pic) { pic = hb(sym.hFrame); if (f > 240) pics++; }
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
  const rows = Object.entries(tot).sort((x, y) => y[1] - x[1]).slice(0, topN);
  console.log(`${mode}: ${pics} pictures in ${f - 240} frames; cycles a picture by routine`);
  for (const [n, c] of rows) console.log(String(Math.round(c * STEP / 4 / pics)).padStart(7), n);
})();
