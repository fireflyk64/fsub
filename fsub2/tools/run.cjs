// Run the ROM headless in binjgb (CGB, double speed modelled).
// (VIDEO=file.rgba writes every frame raw; ffmpeg -f rawvideo -pix_fmt rgba -s 160x144 -r 59.73 turns it into a film)
// usage: node tools/run.cjs FRAMES "B:0-999,R:100-160,L:300-330" OUTDIR [shotEvery]
//   writes OUTDIR/states.json (per frame: car state, the finished line buffer, spans, load)
//   and OUTDIR/f####.rgba screenshots (raw 160x144 RGBA) every shotEvery frames.
const fs = require('fs');
const path = require('path');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));

function symbols(file) {
  const out = {};
  for (const line of fs.readFileSync(file, 'utf8').split('\n')) {
    const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(line);
    if (m) out[m[3]] = parseInt(m[2], 16);
  }
  return out;
}

function parseScript(text) {
  const ev = [];
  for (const part of (text || '').split(',').filter(Boolean)) {
    const m = /^([A-Za-z]+):(\d+)-(\d+)$/.exec(part);
    if (!m) throw new Error('bad script item ' + part);
    ev.push({ key: m[1], from: +m[2], to: +m[3] });
  }
  return ev;
}

(async () => {
  const root = path.join(__dirname, '..');
  const frames = +(process.argv[2] || 300);
  const script = parseScript(process.argv[3]);
  const outDir = process.argv[4] || path.join(root, 'build/run');
  const shotEvery = +(process.argv[5] || 0);
  fs.mkdirSync(outDir, { recursive: true });
  const B = process.env.DMG ? 'build/dmg' : 'build';       // DMG=1: the original Game Boy's ROM
  const sym = symbols(path.join(root, B, 'fsub2.sym'));
  const rom = fs.readFileSync(path.join(root, B, 'fsub2.gb'));
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({
    instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; },
  });
  const romPtr = m._malloc(rom.length);
  m.HEAPU8.set(rom, romPtr);
  const e = m._emulator_new_simple(romPtr, rom.length, 44100, 4096, 0);
  if (!e) throw new Error('emulator_new failed');
  const joy = m._joypad_new();
  m._emulator_set_default_joypad_callback(e, joy);
  const setters = { A: m._set_joyp_A, B: m._set_joyp_B, U: m._set_joyp_up, D: m._set_joyp_down,
                    L: m._set_joyp_left, R: m._set_joyp_right, S: m._set_joyp_start, s: m._set_joyp_select };
  const wram = m._emulator_get_wram_ptr(e);
  const hram = m._emulator_get_hram_ptr(e);
  const rb = (a) => (a >= 0xFF80 ? m.HEAPU8[hram + a - 0xFF80] : m.HEAPU8[wram + a - 0xC000]);
  const rw = (a) => rb(a) | (rb(a + 1) << 8);
  const page = (hi) => Array.from(m.HEAPU8.subarray(wram + (hi << 8) - 0xC000, wram + (hi << 8) - 0xC000 + 256));
  const fbPtr = m._get_frame_buffer_ptr(e);
  const video = process.env.VIDEO ? fs.openSync(process.env.VIDEO, 'w') : 0;   // raw RGBA, every frame
  const states = [];
  let dmgL1 = 0, dmgL2 = 0;
  if (process.env.DMG) {
    const split = +/DEF D_SPLIT EQU (\d+)/.exec(fs.readFileSync(path.join(root, B, 'data.inc'), 'utf8'))[1];
    dmgL1 = split - 8 + 1; dmgL2 = (88 - split) / 2 - 1;
  }
  let rng = 12345, mood = 0;
  const frame1 = () => { for (;;) { const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4); if (ev & 1) break; } };
  // the menu comes up first: set its lines (TRACK, CAR, LEVEL, MODE, ENGINE), then Start
  for (let i = 0; i < 8; i++) frame1();
  { const w = m._emulator_get_wram_ptr(e), at = sym.wTrack - 0xC000;
    const set = (i, name, dflt) => { m.HEAPU8[w + at + i] = +(process.env[name] || dflt); };
    set(0, 'TRACK', 0); set(1, 'CAR', 0); set(2, 'LEVEL', 3); set(3, 'MODE', 0); set(4, 'ENGINE', 0); set(5, 'COLOUR', 0); }
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1();
  m._set_joyp_start(e, 0);
  for (let f = 0; f < frames; f++) {
    const held = {};
    for (const k of Object.keys(setters)) held[k] = script.some((s) => s.key === k && f >= s.from && f <= s.to);
    if (script.some((s) => s.key === 'auto' && f >= s.from && f <= s.to)) {
      // a plain driver: hold the throttle, aim back at the middle of the road
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      const want = Math.max(-12, Math.min(12, -a * 0.35));
      held.B = true;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
    }
    const on = (name) => script.some((s) => s.key === name && f >= s.from && f <= s.to);
    for (const [name, target] of [['left', -34], ['right', 34]]) if (on(name)) {     // keep to one side of the road
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      const want = Math.max(-12, Math.min(12, -(a - target) * 0.35));
      held.B = true;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
    }
    if (on('racer')) {        // a competent player: takes boost pads, keeps off dirt and barriers, fires its boosts
      const things = JSON.parse(fs.readFileSync(path.join(root, 'design/data/tracks.json'))).tracks[+(process.env.TRACK || 0)].things;
      const sU = rb(sym.wS + 1) | (rb(sym.wS + 2) << 8), chunk = sU >> 8, into = sU & 255;
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      let target = 0;
      for (let k = 2; k >= 0; k--) {
        const code = things[(chunk + k) & 63];
        if (k === 0 && into > 110) continue;
        if (code === 8) target = -34; else if (code === 9) target = 34;
        else if (code === 6) target = 30; else if (code === 7) target = -30;
        else if (code >= 2 && code <= 5) target = (code - 2) < 2 ? 28 : -28;
      }
      const want = Math.max(-10, Math.min(10, -(a - target) * 0.3));
      held.B = true;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
      held.U = (f % 30) === 0 && rb(sym.wBoost) === 0 && rb(sym.wCurve) === 0;
    }
    if (on('icy')) {          // the plain driver, braking for a bend in ice (BLUE DEEP): under ICY_SPEED (5.7) into it
      const t = JSON.parse(fs.readFileSync(path.join(root, 'design/data/tracks.json'))).tracks[+(process.env.TRACK || 0)];
      const chunk = rb(sym.wS + 2) & 63, ice = t.ice_per_chunk || [];
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      const want = Math.max(-12, Math.min(12, -a * 0.35));
      const bendSoon = [0, 1, 2].some((k) => ice[(chunk + k) & 63] && (t.bend_per_chunk[(chunk + k) & 63] & 127) !== 32);
      const slow = bendSoon && rw(sym.wSpeed) / 256 > +(process.env.ICY_SPEED || 5.7);
      held.B = !slow; held.A = slow;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
    }
    if (on('weave')) { held.B = true; held[(f >> 5) & 1 ? 'L' : 'R'] = true; }       // rough: swing side to side
    if (on('wall')) { held.B = true; held[(f >> 8) & 1 ? 'L' : 'R'] = true; }        // lean on a rail
    if (on('rand')) {                                                                // random stabs
      rng = (rng * 1103515245 + 12345) >>> 0;
      if (f % 12 === 0) mood = (rng >>> 16) % 5;
      held.B = mood !== 4; held.A = mood === 4; held.L = mood === 1; held.R = mood === 2;
    }
    if (process.env.NOSE && rb(sym.wAir)) held[process.env.NOSE] = true;          // NOSE=D|U: held while in the air
    for (const k of Object.keys(setters)) setters[k](e, held[k] ? 1 : 0);
    for (const pk of (process.env.POKE || '').split(',').filter(Boolean)) {     // POKE=wLap=3@2000,...
      const mm = /^(\w+)(?:\+(\d+))?=(\d+)@(\d+)$/.exec(pk);
      if (mm && +mm[4] === f) m.HEAPU8[wram + sym[mm[1]] + +(mm[2] || 0) - 0xC000] = +mm[3];
    }
    if (!process.env.MORTAL && sym.wHealth) m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;   // (the test drivers lean on rails: keep them in the race)
    for (;;) {
      const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4);
      if (ev & 16) throw new Error('invalid opcode at frame ' + f);
      if (ev & 1) break;
    }
    const ready = rb(sym.hReady);
    states.push({
      f, ready,
      s: rb(sym.wS) | (rb(sym.wS + 1) << 8) | (rb(sym.wS + 2) << 16),
      a: rw(sym.wA), theta: rb(sym.wTheta) | (rb(sym.wTheta + 1) << 8) | (rb(sym.wTheta + 2) << 16),
      speed: rw(sym.wSpeed), turn: rw(sym.wTurn), cell: rb(sym.hCell), sub: rb(sym.hSub), ti: rb(sym.hTi),
      mom: rw(sym.wMom), ease: rb(sym.wRailEase), wall: rb(sym.wWall), noc: rb(sym.wNoControl), stage: rw(sym.wStage), keys: rb(sym.wDKeys),
      riv: [0, 1, 2, 3, 4, 5, 6].map((i) => [rb(sym.wRivals + 16 * i + 9), rb(sym.wRivals + 16 * i + 14)]),   // ground line, lean
      hop: [0, 1, 2, 3, 4, 5, 6].map((i) => [rw(sym.wRivals + 16 * i + 1) << 16 >> 16, rb(sym.wRivals + 16 * i + 13)]),   // units ahead, frames of flight left
      air: rb(sym.wAir), z: rb(sym.wZ + 1), dirt: rb(sym.wDirt), health: rb(sym.wHealth),
      k: rw(sym.hKeep), load: rb(sym.hLoad), loadMax: rb(sym.hLoadMax), frame: rb(sym.hFrame),
      // (DMG: a buffer is the ends of two pages, records of SCY, SCX, BGP: here one after the other)
      // (DMG: the buffer on the screen, which the frame between two pictures slides; PROF builds: the state it slid to)
      ...(sym.wMidState ? { mid: [rb(sym.wMidState) | (rb(sym.wMidState + 1) << 8) | (rb(sym.wMidState + 2) << 16), rw(sym.wMidState + 3), rw(sym.wMidState + 5)] } : {}),
      ...(process.env.DMG ? { fhi: rb(sym.hFrontHi), loadPic: rb(sym.hLoadPic), front: page(rb(sym.hFrontHi)).slice(256 - 3 * dmgL1).concat(page(rb(sym.hFrontHi) + 0x18).slice(256 - 3 * dmgL2)) } : {}),
      buf: !ready ? null : process.env.DMG ? page(ready).slice(256 - 3 * dmgL1).concat(page(ready + 0x18).slice(256 - 3 * dmgL2)) : page(ready),
      spanL: page(sym.wSpanL >> 8).slice(8, 88), spanR: page(sym.wSpanR >> 8).slice(8, 88),
    });
    if (video) fs.writeSync(video, m.HEAPU8.subarray(fbPtr, fbPtr + 160 * 144 * 4));
    if (shotEvery && f % shotEvery === 0) {
      fs.writeFileSync(path.join(outDir, 'f' + String(f).padStart(5, '0') + '.rgba'),
                       m.HEAPU8.subarray(fbPtr, fbPtr + 160 * 144 * 4));
    }
  }
  fs.writeFileSync(path.join(outDir, 'states.json'), JSON.stringify(states));
  const last = states[states.length - 1];
  if (process.env.RIVALS) console.log('rivals (laps up, units ahead):', [0,1,2,3,4,5,6].map((i) => { const b = sym.wRivals + 16 * i; return (rb(b + 11) << 24 >> 24) + '/' + (rw(b + 1) << 16 >> 16); }).join('  '));
  const loads = states.map((s) => (s.load >= 144 ? s.load - 144 : s.load + 10));
  console.log(`ran ${frames} frames; game frames ${last.frame}; s=${(last.s / 256).toFixed(1)} a=${((last.a << 16 >> 16) / 256).toFixed(2)} ` +
              `theta=${((last.theta << 8 >> 8) / 65536).toFixed(2)} speed=${(last.speed / 256).toFixed(2)}; ` +
              `state ${rb(sym.wState)} lap ${rb(sym.wLap)} place ${rb(sym.wPlace)}; late ${sym.wLateCount ? rw(sym.wLateCount) : '-'}; work ends on line (of 154 from VBlank): avg ${(loads.reduce((x, y) => x + y, 0) / loads.length).toFixed(1)} max ${Math.max(...loads)}; loadMax=${last.loadMax}`);
  if (process.env.DMG) {
    // a picture is meant to stay two frames: how long each did (frames between pictures)
    const held = {}; let since = 0, prev = states[0].frame, n = 0;
    for (const st of states.slice(1)) {
      since++;
      if (st.frame !== prev) { held[since] = (held[since] || 0) + 1; n++; since = 0; prev = st.frame; }
    }
    console.log('pictures: ' + n + ' (' + (n * 59.73 / frames).toFixed(1) + ' a second); frames each stayed: ' +
                Object.keys(held).sort().map((k) => k + ': ' + held[k]).join(', ') +
                '; heaviest ' + (last.loadMax / 77 * 100).toFixed(0) + '% of a frame... ' + (last.loadMax / 154 * 100).toFixed(0) + '% of two');
  }
})().catch((err) => { console.error(err); process.exit(1); });
