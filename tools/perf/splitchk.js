// node splitchk.js ROOT TRACK FRAMES: every frame, the registers at lines 5, 20 and 60
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], TRACK = +process.argv[3], FRAMES = +process.argv[4];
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
  let bad = {}, n = 0;
  for (let f = 0; f < FRAMES; f++) {
    const s16 = v => (v << 16) >> 16;
    const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
    const want = Math.max(-16, Math.min(16, -x / 4));
    m._set_joyp_left(e, fac > want + 1 ? 1 : 0); m._set_joyp_right(e, fac < want - 1 ? 1 : 0);
    const line = 70224 / 154;
    const waitLY = ly => { for (let k = 0; k < 4 * 160; k++) { ticks += line / 4; for (;;) { if (m._emulator_run_until_f64(e, ticks) & 4) break; } if (rd(0xff44) === ly) break; } return { ly: rd(0xff44), scx: rd(0xff43), lcdc: rd(0xff40) }; };
    waitLY(144);
    const a = waitLY(5), b = waitLY(20), c = waitLY(60);
    const sky = rd(rd(sym.hFront) * 256 + 256 + 16);
    if (a.ly !== 5 || c.ly !== 60) bad.sample = (bad.sample || 0) + 1;
    if (a.scx !== 0) bad.mapTurned = (bad.mapTurned || 0) + 1;
    if (b.scx !== sky) bad.skyNotTurned = (bad.skyNotTurned || 0) + 1;
    if (c.lcdc !== 0xA7) bad['noSplit' + c.lcdc.toString(16)] = (bad['noSplit' + c.lcdc.toString(16)] || 0) + 1;
    n++;
  }
  console.log(`track ${TRACK}: ${n} frames, problems ${JSON.stringify(bad)}`);
})();
