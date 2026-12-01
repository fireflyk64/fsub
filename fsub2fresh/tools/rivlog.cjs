// Log the rivals while a scripted driver runs: bumps, order, where each is.
// usage: node tools/rivlog.cjs FRAMES "B:0-999,R:20-40"
const fs = require('fs');
const path = require('path');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
(async () => {
  const root = path.join(__dirname, '..');
  const frames = +(process.argv[2] || 600);
  const script = (process.argv[3] || '').split(',').filter(Boolean).map((p) => { const m = /^([A-Za-z]+):(\d+)-(\d+)$/.exec(p); return { key: m[1], from: +m[2], to: +m[3] }; });
  const sym = {};
  for (const line of fs.readFileSync(path.join(root, 'build/fsub2.sym'), 'utf8').split('\n')) { const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(line); if (m) sym[m[3]] = parseInt(m[2], 16); }
  const rom = fs.readFileSync(path.join(root, 'build/fsub2.gb'));
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const romPtr = m._malloc(rom.length); m.HEAPU8.set(rom, romPtr);
  const e = m._emulator_new_simple(romPtr, rom.length, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const set = { A: m._set_joyp_A, B: m._set_joyp_B, L: m._set_joyp_left, R: m._set_joyp_right, D: m._set_joyp_down };
  const wram = m._emulator_get_wram_ptr(e);
  const rb = (a) => m.HEAPU8[wram + a - 0xC000];
  const s16 = (a) => (rb(a) | (rb(a + 1) << 8)) << 16 >> 16;
  let lastShove = 0;
  for (let f = 0; f < frames; f++) {
    for (const k of Object.keys(set)) set[k](e, script.some((s) => s.key === k && f >= s.from && f <= s.to) ? 1 : 0);
    for (;;) { const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4); if (ev & 1) break; }
    const shove = s16(sym.wShove);
    const riv = [];
    for (let i = 0; i < 7; i++) { const b = sym.wRivals + 16 * i; riv.push({ rel: s16(b + 1), stun: rb(b + 4), a: rb(b + 5) << 24 >> 24, aim: rb(b + 6) << 24 >> 24, pace: rb(b + 8), d: rb(b + 9), x: rb(b + 10) }); }
    if ((shove && !lastShove) || f % 120 === 0) {
      console.log(`f${f} a=${(s16(sym.wA) / 256).toFixed(1)} speed=${(s16(sym.wSpeed) / 256).toFixed(2)} shove=${shove} order=${[0,1,2,3,4,5,6].map((i) => rb(sym.wOrder + i) / 16).join('')}`);
      console.log('   ' + riv.map((r) => `${r.rel}/${r.a}${r.stun ? '*' + r.stun : ''} d${r.d}`).join('  '));
    }
    lastShove = shove;
  }
})();
