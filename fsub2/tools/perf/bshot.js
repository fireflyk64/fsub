// binjgb screenshots: node bshot.js ROOT TRACK FRAMES,.. OUT.raw  (RGBA 160x144 per shot, appended)
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], TRACK = +process.argv[3], AT = process.argv[4].split(',').map(Number), OUT = process.argv[5];
vm.runInThisContext(fs.readFileSync(ROOT + '/web/binjgb.js', 'utf8') + '\nglobalThis.Binjgb = Binjgb;');
const sym = {};
for (const l of fs.readFileSync(ROOT + '/fzero.sym', 'utf8').split('\n')) { const m = l.match(/^[0-9a-f]+:([0-9a-f]{4}) ([\w.]+)$/i); if (m) sym[m[2]] = parseInt(m[1], 16); }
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
  const out = [];
  for (let f = 0; f <= Math.max(...AT); f++) {
    const s16 = v => (v << 16) >> 16;
    const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
    const want = Math.max(-16, Math.min(16, -x / 4));
    m._set_joyp_left(e, fac > want + 1 ? 1 : 0); m._set_joyp_right(e, fac < want - 1 ? 1 : 0);
    frame();
    if (AT.includes(f)) { const fb = m._get_frame_buffer_ptr(e); out.push(Buffer.from(new Uint8Array(m.HEAP8.buffer, fb, 160 * 144 * 4))); }
  }
  fs.writeFileSync(OUT, Buffer.concat(out));
})();
