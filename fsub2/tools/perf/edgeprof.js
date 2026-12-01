// per picture: which routines its edge phase (wRPhase 3) spent its samples in.  node edgeprof.js ROOT TRACK FRAMES
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], TRACK = +process.argv[3], FRAMES = +process.argv[4];
vm.runInThisContext(fs.readFileSync(ROOT + '/web/binjgb.js', 'utf8') + '\nglobalThis.Binjgb = Binjgb;');
const sym = {}, syms = [];
for (const l of fs.readFileSync(ROOT + '/fzero.sym', 'utf8').split('\n')) { const m = l.match(/^([0-9a-f]+):([0-9a-f]{4}) ([\w.]+)$/i); if (m) { sym[m[3]] = parseInt(m[2], 16); syms.push([parseInt(m[1], 16), parseInt(m[2], 16), m[3]]); } }
syms.sort((a, b) => a[1] - b[1]);
const nm = pc => { let b = '?'; for (const [bk, v, k] of syms) { if (v <= pc && (pc < 0x4000 || pc >= 0x8000 || bk === 11 || v < 0x4000)) b = (process.env.FINE ? k : k.split('.')[0]); else if (v > pc) break; } return b; };
(async () => {
  const wasm = fs.readFileSync(ROOT + '/web/binjgb.wasm');
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const rom = fs.readFileSync(ROOT + '/fzero.gb'); const size = (rom.length + 0x7fff) & ~0x7fff;
  const ptr = m._malloc(size); new Uint8Array(m.HEAP8.buffer, ptr, size).fill(0).set(rom);
  const e = m._emulator_new_simple(ptr, size, 44100, 4096, 2); m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const rd = a => m._emulator_read_mem(e, a), wr = (a, v) => m._emulator_write_mem(e, a, v);
  let ticks = 0; const frame = () => { ticks += 70224; for (;;) { if (m._emulator_run_until_f64(e, ticks) & 4) break; } };
  for (let i = 0; i < 120; i++) frame();
  wr(sym.hTrackNo, TRACK); wr(sym.hLevel, 3); wr(sym.wMenuDirty, 1);
  for (let i = 0; i < 4; i++) frame();
  m._set_joyp_start(e, 1); for (let i = 0; i < 4; i++) frame(); m._set_joyp_start(e, 0);
  for (let i = 0; i < 20; i++) frame(); m._set_joyp_B(e, 1);
  for (let i = 0; i < 600 && rd(sym.hCount) !== 0; i++) frame();
  const STEP = 70224 / 616, s16 = v => (v << 16) >> 16;
  const pics = []; let cur = { c: {}, n: 0 }, lastGen = rd(sym.wRoadGen);
  for (let k = 0; k < FRAMES * 616; k++) {
    if (k % 616 === 0) {
      const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
      const DRV = process.env.DRV || 'center', fr = k / 616;
      let want = Math.max(-16, Math.min(16, -x / 4)), L, R;
      if (DRV === 'weave2') { want = Math.max(-26, Math.min(26, -x / 2 + 22 * Math.sin(fr / 25))); }
      L = fac > want + 1 ? 1 : 0; R = fac < want - 1 ? 1 : 0;
      if (DRV === 'rand') { if (fr % 20 === 0) globalThis.rk = (globalThis.rs = ((globalThis.rs || 12345) * 1103515245 + 12345) >>> 0) >>> 16 & 3; L = globalThis.rk === 1 ? 1 : 0; R = globalThis.rk === 2 ? 1 : 0; }
      m._set_joyp_left(e, L); m._set_joyp_right(e, R);
    }
    ticks += STEP; for (;;) { if (m._emulator_run_until_f64(e, ticks) & 4) break; }
    const g = rd(sym.wRoadGen);
    if (g !== lastGen) { cur.nv = rd(sym.wRNV); cur.pre = rd(sym.wRPre); cur.mom = [0,1,2,3,4,5,6,7].map(i => rd(sym.wRMom + i)); cur.at = Math.floor(k / 616); pics.push(cur); cur = { c: {}, n: 0 }; lastGen = g; }
    const part = rd(sym.wLoopPart);
    if ((part === 3 || part === 7) && rd(sym.wRPhase) === 3) {
      const pc = m._emulator_get_PC(e);
      const n = pc >= 0x48 && pc < 0x100 ? 'ISR' : nm(pc);
      cur.c[n] = (cur.c[n] || 0) + 1; cur.n++;
    }
  }
  pics.sort((a, b) => b.n - a.n);
  const show = (label, ps) => {
    const tot = {}; let n = 0; for (const p of ps) { n += p.n; for (const [k, v] of Object.entries(p.c)) tot[k] = (tot[k] || 0) + v; }
    console.log(label, `${ps.length} pictures, edge samples each ${Math.round(n / ps.length)} (x57 cycles), nv ${(ps.reduce((a, p) => a + p.nv, 0) / ps.length).toFixed(1)}:`,
      Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k, v]) => `${k} ${Math.round(v / ps.length)}`).join(', '));
  };
  for (const p of pics.slice(0, 3)) console.log('heaviest: frame', p.at, 'nv', p.nv, 'pre', p.pre, 'moment', JSON.stringify(p.mom), 'samples', p.n, JSON.stringify(Object.entries(p.c).sort((a, b) => b[1] - a[1]).slice(0, 14)));
  show('heaviest 5%', pics.slice(0, Math.ceil(pics.length / 20)));
  show('median band', pics.slice(Math.floor(pics.length * 0.45), Math.floor(pics.length * 0.55)));
})();
