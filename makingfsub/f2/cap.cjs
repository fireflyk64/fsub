// Captures of fsub2 (fsub2fresh) for the write-up's figures: every frame's screen, the car's
// state, the line buffer the screen was drawn from, and the ground's palettes.
// usage: [TRACK=n LEVEL=n CAR=n] node cap.cjs OUTDIR FRAMES DRIVER [ROM]
//   DRIVER: racer | auto | weave | none           ROM: default ../../fsub2fresh/build/fsub2.gb
//   PROF=a-b (with a ROM built with -D PROF): sample the program counter, LY and the main
//   loop's phase every 19 ticks during frames a..b, into OUTDIR/prof.json
// writes OUTDIR/frames.rgba (160x144 RGBA, every frame) and OUTDIR/states.json
const fs = require('fs');
const path = require('path');
const FRESH = path.join(__dirname, '../../fsub2fresh');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));

(async () => {
  const [outDir, framesArg, driver = 'racer', romArg] = process.argv.slice(2);
  const frames = +framesArg;
  const romPath = romArg || path.join(FRESH, 'build/fsub2.gb');
  const sym = {};
  for (const l of fs.readFileSync(romPath.replace(/\.gbc?$/, '.sym'), 'utf8').split('\n')) {
    const m = /^[0-9a-f]+:([0-9a-f]+) (\S+)/i.exec(l);
    if (m) sym[m[2]] = parseInt(m[1], 16);
  }
  fs.mkdirSync(outDir, { recursive: true });
  const rom = fs.readFileSync(romPath);
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const p = m._malloc(rom.length);
  m.HEAPU8.set(rom, p);
  const e = m._emulator_new_simple(p, rom.length, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const wram = m._emulator_get_wram_ptr(e), hram = m._emulator_get_hram_ptr(e);
  const rb = (a) => (a >= 0xFF80 ? m.HEAPU8[hram + a - 0xFF80] : m.HEAPU8[wram + a - 0xC000]);
  const rw = (a) => rb(a) | (rb(a + 1) << 8);
  const page = (hi) => Array.from(m.HEAPU8.subarray(wram + (hi << 8) - 0xC000, wram + (hi << 8) - 0xC000 + 256));
  const fb = m._get_frame_buffer_ptr(e);
  const frame1 = () => { for (;;) { if (m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4) & 1) break; } };
  for (let i = 0; i < 8; i++) frame1();
  const at = sym.wTrack - 0xC000;
  [['TRACK', 0], ['CAR', 0], ['LEVEL', 1], ['MODE', 0], ['ENGINE', 0], ['COLOUR', 0]].forEach(([k, d], i) => { m.HEAPU8[wram + at + i] = +(process.env[k] || d); });
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1(); m._set_joyp_start(e, 0);
  const track = JSON.parse(fs.readFileSync(path.join(FRESH, '../fsub2/design/data/tracks.json'))).tracks[+(process.env.TRACK || 0)];
  const pm = /^(\d+)-(\d+)$/.exec(process.env.PROF || ''), pa = pm ? +pm[1] : -1, pb = pm ? +pm[2] : -1;
  const video = fs.openSync(path.join(outDir, 'frames.rgba'), 'w');
  const states = [], prof = [];
  for (let f = 0; f < frames; f++) {
    const held = {};
    const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
    const steer = (target, gain, lim) => {
      const want = Math.max(-lim, Math.min(lim, -(a - target) * gain));
      held.B = true;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
    };
    if (driver === 'auto') steer(0, 0.35, 12);
    if (driver === 'weave') { held.B = true; held[(f >> 5) & 1 ? 'L' : 'R'] = true; }
    if (driver === 'weave2') steer(30 * Math.sin(2 * Math.PI * f / (+process.env.PERIOD || 150)), 0.3, 12);   // smooth S-curves, inside the rails
    if (driver === 'racer' || driver === 'weave3') {
      const sU = rb(sym.wS + 1) | (rb(sym.wS + 2) << 8), chunk = sU >> 8, into = sU & 255;
      let target = 0;
      for (let k = 2; k >= 0; k--) {
        const code = track.things[(chunk + k) & 63];
        if (k === 0 && into > 110) continue;
        if (code === 8) target = -34; else if (code === 9) target = 34;
        else if (code === 6) target = 30; else if (code === 7) target = -30;
        else if (code >= 2 && code <= 5) target = (code - 2) < 2 ? 28 : -28;
      }
      if (driver === 'weave3') {             // S-curves, but around what lies on the road
        steer(target || 30 * Math.sin(2 * Math.PI * f / (+process.env.PERIOD || 150)), 0.3, 12);
      } else {
        steer(target, 0.3, 10);
        held.U = (f % 30) === 0 && rb(sym.wBoost) === 0 && rb(sym.wCurve) === 0;
      }
    }
    if (sym.wHealth) m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
    m._set_joyp_A(e, held.A ? 1 : 0); m._set_joyp_B(e, held.B ? 1 : 0); m._set_joyp_up(e, held.U ? 1 : 0);
    m._set_joyp_left(e, held.L ? 1 : 0); m._set_joyp_right(e, held.R ? 1 : 0);
    const shownHi = rb(sym.hFrontHi), skyX = rb(sym.hSkyX);
    const shown = page(shownHi), pal = page(sym.wPalData >> 8);
    let samples = null;
    if (f >= pa && f <= pb) samples = [];
    for (;;) {
      const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + (samples ? 19 : 70224 * 4));
      if (samples) {
        const pc = m._emulator_get_PC(e);
        const isr = pc >= 0x40 && pc < 0xA0 ? 'stat' : (pc >= sym.VBlankISR && pc < sym.Boot) || pc >= 0xFF80 ? 'vblank' : null;
        samples.push([m._emulator_read_mem(e, 0xFF44), isr || rb(sym.hPhase), m._emulator_get_ticks_f64(e) % 456]);
      }
      if (ev & 16) throw new Error('invalid opcode at frame ' + f);
      if (ev & 1) break;
    }
    if (samples) prof.push({ f, samples });
    fs.writeSync(video, m.HEAPU8.subarray(fb, fb + 160 * 144 * 4));
    const ready = rb(sym.hReady);
    states.push({
      f, s: rb(sym.wS) | (rb(sym.wS + 1) << 8) | (rb(sym.wS + 2) << 16), a: rw(sym.wA),
      theta: rb(sym.wTheta) | (rb(sym.wTheta + 1) << 8) | (rb(sym.wTheta + 2) << 16),
      speed: rw(sym.wSpeed), cell: rb(sym.hCell), sub: rb(sym.hSub), ti: rb(sym.hTi), k: rw(sym.hKeep),
      load: rb(sym.hLoad), ready, buf: ready ? page(ready) : null,
      spanL: page(sym.wSpanL >> 8), spanR: page(sym.wSpanR >> 8), pic: page(sym.wPic >> 8),
      shown, skyX, pal, scy0: m._emulator_read_mem(e, 0xFF42),
    });
  }
  fs.writeFileSync(path.join(outDir, 'states.json'), JSON.stringify(states));
  if (prof.length) fs.writeFileSync(path.join(outDir, 'prof.json'), JSON.stringify(prof));
  console.log(`cap: ${frames} frames into ${outDir}`);
})().catch((err) => { console.error(err); process.exit(1); });
