// Screenshots and sound of the built ROM for design/: node export_design.js ROOT OUTDIR
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], OUT = process.argv[3]; fs.mkdirSync(OUT, { recursive: true });
vm.runInThisContext(fs.readFileSync(ROOT + '/web/binjgb.js', 'utf8') + '\nglobalThis.Binjgb = Binjgb;');
const sym = {};
for (const l of fs.readFileSync(ROOT + '/fzero.sym', 'utf8').split('\n')) { const m = l.match(/^[0-9a-f]+:([0-9a-f]{4}) ([\w.]+)$/i); if (m) sym[m[2]] = parseInt(m[1], 16); }
const NAMES = ['neo_city', 'blue_deep', 'gold_wind', 'old_port'];
(async () => {
  const wasm = fs.readFileSync(ROOT + '/web/binjgb.wasm');
  for (let TRACK = 0; TRACK < 4; TRACK++) {
    const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
    const rom = fs.readFileSync(ROOT + '/fzero.gb'); const size = (rom.length + 0x7fff) & ~0x7fff;
    const ptr = m._malloc(size); new Uint8Array(m.HEAP8.buffer, ptr, size).fill(0).set(rom);
    const e = m._emulator_new_simple(ptr, size, 44100, 4096, 2); m._emulator_set_default_joypad_callback(e, m._joypad_new());
    const rd = a => m._emulator_read_mem(e, a), wr = (a, v) => m._emulator_write_mem(e, a, v);
    const shots = [], pcm = []; let ticks = 0, rec = false;
    const frame = () => { ticks += 70224; for (;;) { const ev = m._emulator_run_until_f64(e, ticks); if (ev & 2) { if (rec) pcm.push(Buffer.from(new Uint8Array(m.HEAP8.buffer, m._get_audio_buffer_ptr(e), m._get_audio_buffer_capacity(e)))); } if (ev & 4) break; } };
    const shot = () => shots.push(Buffer.from(new Uint8Array(m.HEAP8.buffer, m._get_frame_buffer_ptr(e), 160 * 144 * 4)));
    for (let i = 0; i < 120; i++) frame();
    if (TRACK === 0) { shot(); fs.writeFileSync(OUT + '/menu.raw', Buffer.concat(shots)); shots.length = 0; }
    wr(sym.hTrackNo, TRACK); wr(sym.hLevel, 3); wr(sym.wMenuDirty, 1);
    for (let i = 0; i < 4; i++) frame();
    m._set_joyp_start(e, 1); for (let i = 0; i < 4; i++) frame(); m._set_joyp_start(e, 0);
    for (let i = 0; i < 40; i++) frame(); shot();                      // the grid
    m._set_joyp_B(e, 1); rec = true;
    const s16 = v => (v << 16) >> 16;
    for (let f = 0; f < 2400; f++) {
      const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
      const want = Math.max(-20, Math.min(20, -x / 3 + 10 * Math.sin(f / 40)));
      m._set_joyp_left(e, fac > want + 1 ? 1 : 0); m._set_joyp_right(e, fac < want - 1 ? 1 : 0);
      frame();
      if (f % 300 === 299) shot();
    }
    fs.writeFileSync(OUT + '/' + NAMES[TRACK] + '.raw', Buffer.concat(shots));
    fs.writeFileSync(OUT + '/' + NAMES[TRACK] + '_ingame.pcm', Buffer.concat(pcm));
    console.log(NAMES[TRACK], shots.length, 'shots', pcm.length, 'audio buffers');
  }
})();
