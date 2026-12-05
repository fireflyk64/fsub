// Captures of the first F-Sub 2 (the 30 Hz build the page plays as ?build=old; its source is the
// git tag fsub2-30hz, which make.sh builds into ../cap2/fsub2-30hz/fsub2), driven
// like cap.cjs's weave3: S-curves about the middle of the road, around what lies on it.
// usage: [TRACK=n LEVEL=n PERIOD=frames] node capold.cjs OUTDIR FRAMES [ROM]
//   ROM: default ../cap2/fsub2-30hz/fsub2/fzero.gb (its .sym beside it)
// writes OUTDIR/frames.rgba (160x144 RGBA, every frame) and OUTDIR/states.json
const fs = require('fs');
const path = require('path');
const OLD = path.join(__dirname, '../cap2/fsub2-30hz/fsub2');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));

(async () => {
  const [outDir, framesArg, romArg] = process.argv.slice(2);
  const frames = +framesArg;
  const romPath = romArg || path.join(OLD, 'fzero.gb');
  const sym = {};
  for (const l of fs.readFileSync(romPath.replace(/\.gbc?$/, '.sym'), 'utf8').split('\n')) {
    const m = /^[0-9a-f]+:([0-9a-f]+) ([\w.]+)$/i.exec(l);
    if (m) sym[m[2]] = parseInt(m[1], 16);
  }
  fs.mkdirSync(outDir, { recursive: true });
  const rom = fs.readFileSync(romPath);
  const size = (rom.length + 0x7fff) & ~0x7fff;
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const p = m._malloc(size);
  m.HEAPU8.fill(0, p, p + size);
  m.HEAPU8.set(rom, p);
  const e = m._emulator_new_simple(p, size, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const rd = (a) => m._emulator_read_mem(e, a), wr = (a, v) => m._emulator_write_mem(e, a, v);
  const s16 = (v) => (v << 16) >> 16;
  const fb = m._get_frame_buffer_ptr(e);
  const frame1 = () => { for (;;) { if (m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4) & 1) break; } };
  // the menu: track and rivals, then Start (as fsub2/tools/perf/bshot.js)
  for (let i = 0; i < 120; i++) frame1();
  wr(sym.hTrackNo, +(process.env.TRACK || 0)); wr(sym.hLevel, +(process.env.LEVEL || 1)); wr(sym.wMenuDirty, 1);
  for (let i = 0; i < 4; i++) frame1();
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1(); m._set_joyp_start(e, 0);
  const track = JSON.parse(fs.readFileSync(path.join(OLD, 'design/data/tracks.json'))).tracks[+(process.env.TRACK || 0)];
  const W = 104 / 64;                         // cap.cjs's lane offsets are in fsub2fresh's wA units
  const video = fs.openSync(path.join(outDir, 'frames.rgba'), 'w');
  const states = [];
  for (let f = 0; f < frames; f++) {
    const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256;           // world units, 0 = centre line
    const fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256; // steps of 1.875 degrees
    const chunk = rd(sym.hPos + 2) & 63, into = rd(sym.hPos + 1);
    let target = 0;
    for (let k = 2; k >= 0; k--) {
      const code = track.things[(chunk + k) & 63];
      if (k === 0 && into > 110) continue;
      if (code === 8) target = -34; else if (code === 9) target = 34;
      else if (code === 6) target = 30; else if (code === 7) target = -30;
      else if (code >= 2 && code <= 5) target = (code - 2) < 2 ? 28 : -28;
    }
    target = (target || 30 * Math.sin(2 * Math.PI * f / (+process.env.PERIOD || 120))) * W;
    const want = Math.max(-12, Math.min(12, -(x - target) * 0.3 / W));
    wr(sym.hHealth, 64);
    m._set_joyp_B(e, 1);
    m._set_joyp_left(e, fac > want + 0.6 ? 1 : 0);
    m._set_joyp_right(e, fac < want - 0.6 ? 1 : 0);
    for (;;) {
      const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4);
      if (ev & 16) throw new Error('invalid opcode at frame ' + f);
      if (ev & 1) break;
    }
    fs.writeSync(video, m.HEAPU8.subarray(fb, fb + 160 * 144 * 4));
    states.push({ f, x, facing: fac, chunk, into, speed: (rd(sym.hSpeed) | rd(sym.hSpeed + 1) << 8) / 256,
                  gen: sym.wRoadGen ? rd(sym.wRoadGen) : 0, front: rd(sym.hFront) });
  }
  fs.writeFileSync(path.join(outDir, 'states.json'), JSON.stringify(states));
  console.log(`capold: ${frames} frames into ${outDir}`);
})().catch((err) => { console.error(err); process.exit(1); });
