// Per-frame profile: the average frame and the heaviest frames, by routine.
// usage: node tools/profmax.cjs [FRAMES] [auto|weave|wall|rand]
const fs = require('fs');
const path = require('path');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
(async () => {
  const root = path.join(__dirname, '..');
  const frames = +(process.argv[2] || 1200);
  const mode = process.argv[3] || 'auto';
  const syms = [];
  const sym = {};
  for (const line of fs.readFileSync(path.join(root, 'build/fsub2.sym'), 'utf8').split('\n')) {
    const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(line);
    if (!m) continue;
    sym[m[3]] = parseInt(m[2], 16);
    const a = parseInt(m[2], 16);
    if (!m[3].includes('.') && (a < 0x8000 || (a >= 0xC000 && a < 0xE000 && /^[A-Z]/.test(m[3]) ))) syms.push([parseInt(m[1], 16), a, m[3]]);
  }
  syms.sort((a, b) => a[1] - b[1]);
  const rom = fs.readFileSync(path.join(root, 'build/fsub2.gb'));
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const romPtr = m._malloc(rom.length);
  m.HEAPU8.set(rom, romPtr);
  const e = m._emulator_new_simple(romPtr, rom.length, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const wram = m._emulator_get_wram_ptr(e);
  const rw = (a) => m.HEAPU8[wram + a - 0xC000] | (m.HEAPU8[wram + a + 1 - 0xC000] << 8);
  const name = (pc) => {
    let n = '?';
    for (const [b, a, s] of syms) { if (a <= pc) { if (pc < 0x4000 ? b === 0 : true) n = s; } else break; }
    return n;
  };
  const frame1 = () => { for (;;) { if (m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4) & 1) break; } };
  // the menu comes up first: set its lines (TRACK, CAR, LEVEL, MODE, ENGINE), then Start
  for (let i = 0; i < 8; i++) frame1();
  { const w = m._emulator_get_wram_ptr(e), at = sym.wTrack - 0xC000;
    const set = (i, name, dflt) => { m.HEAPU8[w + at + i] = +(process.env[name] || dflt); };
    set(0, 'TRACK', 0); set(1, 'CAR', 0); set(2, 'LEVEL', 3); set(3, 'MODE', 0); set(4, 'ENGINE', 0); set(5, 'COLOUR', 0); }
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1();
  m._set_joyp_start(e, 0);
  const cache = {};
  const STEP = 23;
  let f = 0, cur = {}, rng = 12345, mood = 0;
  const all = [];
  while (f < frames) {
    const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + STEP);
    if (ev & 1) {
      cur._s = (m.HEAPU8[wram + sym.wS + 1 - 0xC000] | (m.HEAPU8[wram + sym.wS + 2 - 0xC000] << 8)) >> 4; cur._cell = m.HEAPU8[m._emulator_get_hram_ptr(e) + sym.hCell - 0xFF80]; all.push(cur); cur = {};
      f++;
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      const h = { B: 1, A: 0, L: 0, R: 0 };
      if (mode === 'auto') { const want = Math.max(-12, Math.min(12, -a * 0.35)); h.R = th < want - 0.6; h.L = th > want + 0.6; }
      if (mode === 'weave') h[(f >> 5) & 1 ? 'L' : 'R'] = 1;
      if (mode === 'wall') h[(f >> 8) & 1 ? 'L' : 'R'] = 1;
      if (mode === 'rand') { rng = (rng * 1103515245 + 12345) >>> 0; if (f % 12 === 0) mood = (rng >>> 16) % 5; h.B = mood !== 4; h.A = mood === 4; h.L = mood === 1; h.R = mood === 2; }
      if (sym.wHealth) m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
      m._set_joyp_B(e, h.B ? 1 : 0); m._set_joyp_A(e, h.A ? 1 : 0); m._set_joyp_left(e, h.L ? 1 : 0); m._set_joyp_right(e, h.R ? 1 : 0);
    }
    const pc = m._emulator_get_PC(e);
    const n = cache[pc] || (cache[pc] = name(pc));
    cur[n] = (cur[n] || 0) + 1;
  }
  const fr = all.slice(30).map((c) => { const d = Object.assign({}, c); delete d._s; delete d._cell; return d; });
  if (process.env.DUMP) fs.writeFileSync(process.env.DUMP, JSON.stringify(all.slice(30).map((c) => [c.RamCode || 0, c._s, c._cell, Object.entries(c).filter(([k]) => k[0] !== '_' && k !== 'MainLoop').reduce((x, y) => x + y[1], 0), c.StatISR || 0, (c.MoreRoad||0)+(c.Project||0)+(c.PlaceRivals||0)+(c.MulU8||0)])));
  if (process.env.TOPN) {
    const b2 = (c) => Object.entries(c).filter(([k]) => k[0] !== '_' && k !== 'MainLoop').reduce((x, y) => x + y[1], 0);
    const srt = all.slice(30).slice().sort((x, y) => b2(y) - b2(x));
    const avgc = {}; for (const c of all.slice(30)) for (const [k, v] of Object.entries(c)) avgc[k] = (avgc[k] || 0) + v / (all.length - 30);
    for (const c of srt.slice(0, +process.env.TOPN)) {
      const diff = Object.entries(c).filter(([k]) => k[0] !== '_' && k !== 'MainLoop').map(([k, v]) => [k, Math.round((v - (avgc[k] || 0)) * STEP / 2)]).sort((x, y) => y[1] - x[1]).slice(0, 7);
      console.log('busy', Math.round(b2(c) * STEP / 2), 's', c._s, 'cell', c._cell, 'over avg:', diff.map((d) => d.join(' ')).join(', '));
    }
  }
  console.log('hLoadMax', m.HEAPU8[m._emulator_get_hram_ptr(e) + sym.hLoadMax - 0xFF80], 'lateCount', rw(sym.wLateCount));
  const tot = (c) => Object.values(c).reduce((x, y) => x + y, 0);
  const busy = (c) => tot(c) - (c.MainLoop || 0);
  const scale = (c) => 35112 / tot(c);
  const names = new Set(); fr.forEach((c) => Object.keys(c).forEach((k) => names.add(k)));
  const avg = {}; for (const k of names) avg[k] = fr.reduce((x, c) => x + (c[k] || 0) * scale(c), 0) / fr.length;
  const sorted = fr.slice().sort((a, b) => busy(b) * scale(b) - busy(a) * scale(a));
  const top = sorted.slice(0, Math.max(1, Math.round(fr.length / 100)));
  const worst = {}; for (const k of names) worst[k] = top.reduce((x, c) => x + (c[k] || 0) * scale(c), 0) / top.length;
  const mx = {}; for (const k of names) mx[k] = Math.max(...fr.map((c) => (c[k] || 0) * scale(c)));
  console.log(`${mode}: ${fr.length} frames.  busy avg ${Math.round(fr.reduce((x, c) => x + busy(c) * scale(c), 0) / fr.length)}, heaviest 1% ${Math.round(top.reduce((x, c) => x + busy(c) * scale(c), 0) / top.length)}, max ${Math.round(busy(sorted[0]) * scale(sorted[0]))} of 35112`);
  console.log('routine               avg   top1%   own max');
  for (const k of [...names].sort((a, b) => avg[b] - avg[a])) if (k !== 'MainLoop' && mx[k] >= 30) console.log(k.padEnd(18), String(Math.round(avg[k])).padStart(6), String(Math.round(worst[k])).padStart(7), String(Math.round(mx[k])).padStart(9));
})();
