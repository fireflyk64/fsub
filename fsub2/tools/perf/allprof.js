// Where all the CPU goes, by routine: node allprof.js ROOT TRACK FRAMES   (DRV=weave2)
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], TRACK = +process.argv[3], FRAMES = +process.argv[4];
vm.runInThisContext(fs.readFileSync(ROOT + '/web/binjgb.js', 'utf8') + '\nglobalThis.Binjgb = Binjgb;');
const sym = {}, byBank = {};
for (const l of fs.readFileSync(ROOT + '/fzero.sym', 'utf8').split('\n')) { const m = l.match(/^([0-9a-f]+):([0-9a-f]{4}) ([\w.]+)$/i); if (m) { sym[m[3]] = parseInt(m[2], 16); if (!m[3].includes('.')) (byBank[parseInt(m[1], 16)] = byBank[parseInt(m[1], 16)] || []).push([parseInt(m[2], 16), m[3]]); } }
for (const b in byBank) byBank[b].sort((a, c) => a[0] - c[0]);
const find = (bank, pc) => { const a = byBank[bank] || []; let lo = 0, hi = a.length - 1, r = '?'; while (lo <= hi) { const mid = (lo + hi) >> 1; if (a[mid][0] <= pc) { r = a[mid][1]; lo = mid + 1; } else hi = mid - 1; } return r; };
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
  const STEP = 70224 / 1232, s16 = v => (v << 16) >> 16, tot = {}; let n = 0;
  const ramFns = [['RamWalk', sym.RamWalk], ['RamWrite', sym.RamWrite], ['RamWriteFast', sym.RamWriteFast], ['RamSlowQ', sym.RamSlowQ], ['RamSlowS', sym.RamSlowS]].sort((a, b) => a[1] - b[1]);
  for (let k = 0; k < FRAMES * 1232; k++) {
    if (k % 1232 === 0) {
      const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256, fr = k / 1232;
      const want = Math.max(-26, Math.min(26, -x / 2 + 22 * Math.sin(fr / 25)));
      m._set_joyp_left(e, fac > want + 1 ? 1 : 0); m._set_joyp_right(e, fac < want - 1 ? 1 : 0);
    }
    ticks += STEP; for (;;) { if (m._emulator_run_until_f64(e, ticks) & 4) break; }
    const pc = m._emulator_get_PC(e); let name;
    if (pc >= 0x48 && pc < 0x100) name = 'StatISR (line interrupt)';
    else if (pc >= 0xff80) name = 'hram (DMA)';
    else if (pc >= 0xC000) { name = 'ram?'; for (const [nm, a] of ramFns) if (a <= pc) name = nm; }
    else if (pc < 0x4000) name = find(0, pc);
    else name = find(m._emulator_read_mem(e, 0x4000) === undefined ? 0 : rd(sym.wRBusy) ? 11 : -1, pc);
    if (name === '?' && pc >= 0x4000) { for (const b of [11, 10, 2, 3, 7, 8, 9, 1, 12]) { const r = find(b, pc); if (r !== '?') { name = r + ' (bank ' + b + '?)'; break; } } }
    tot[name] = (tot[name] || 0) + 1; n++;
  }
  const per = 70224 / 2 * 2 / 1232 * 1;   // M-cycles a sample (double speed): 57/2
  console.log(`track ${TRACK}: cycles per picture (two frames), top routines`);
  for (const [k, v] of Object.entries(tot).sort((a, b) => b[1] - a[1]).slice(0, +process.env.TOP || 34)) console.log(String(Math.round(v / FRAMES * 2 * 28.5)).padStart(7), (100 * v / n).toFixed(1).padStart(5) + '%', k);
})();
