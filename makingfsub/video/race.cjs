// The video's race: a planned drive of fsub (the Color game, ../../fsub2), then replays of it.
//
//   node race.cjs plan  OUT.json [FRAMES]        plan a race: every few frames try several lines across the road
//                                                (from save states) and keep the one that gets furthest
//   node race.cjs dump  IN.json DIR FRAME [COLOUR]   one frame taken apart (VRAM, OAM, palettes, where pixels came from)
//   node race.cjs play  IN.json DIR [COLOUR]     replay the planned keys: DIR/video.mkv (160x144, lossless, every
//                                                frame), DIR/audio.wav, DIR/states.json; COLOUR 0-4 = OFF, MORNING,
//                                                AFTERNOON, SUNSET, EVENING (it only paints: the race is the same)
//   node race.cjs keys  IN.json OUT.bin          the keys the game read at each of its steps (fsub2's demo cartridge:
//                                                make demo): (keys, steps) pairs, a 0 count at the end
// env: TRACK CAR LEVEL (the menu's lines; default NEO CITY, ARROW, NORMAL), ROM (default ../../fsub2/build/fsub2.gb),
//      BINJGB (binjgb's wasm build, default ../../../binjgb/out/Wasm)
//
// The planner's driver is a steering controller towards a place across the road (wA's units, the rail at 42), with
// the throttle held; the choices it weighs are that place, braking for a moment (a brake into a bend charges a boost)
// and firing a boost in hand.  A choice is scored by how far along the lap the car is after HORIZON frames, its speed
// then, and the energy it lost.  Rivals, pads and dirt are found by trying, not read: whatever gets furthest wins.
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const FSUB2 = path.join(__dirname, '../../fsub2');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
const GB_FPS = 4194304 / 70224;           // 59.7275
const RATE = Math.round(44100 * GB_FPS / 60);   // sound made at this rate plays at 44100 in step with 60 pictures a second

async function boot(romPath) {
  const sym = {};
  for (const l of fs.readFileSync(romPath.replace(/\.gbc?$/, '.sym'), 'utf8').split('\n')) {
    const m = /^[0-9a-f]+:([0-9a-f]+) (\S+)/i.exec(l);
    if (m) sym[m[2]] = parseInt(m[1], 16);
  }
  const rom = fs.readFileSync(romPath);
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const p = m._malloc(rom.length);
  m.HEAPU8.set(rom, p);
  const e = m._emulator_new_simple(p, rom.length, RATE, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const wram = m._emulator_get_wram_ptr(e), hram = m._emulator_get_hram_ptr(e);
  const g = { m, e, sym };
  g.rb = (a) => (a >= 0xFF80 ? m.HEAPU8[hram + a - 0xFF80] : m.HEAPU8[wram + a - 0xC000]);
  g.rw = (a) => g.rb(a) | (g.rb(a + 1) << 8);
  g.poke = (a, v) => { m.HEAPU8[wram + a - 0xC000] = v; };
  g.onAudio = null;
  const audioPtr = m._get_audio_buffer_ptr(e);
  g.frame = () => {
    for (;;) {
      const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 70224 * 4);
      if (ev & 16) throw new Error('invalid opcode');
      if ((ev & 2) && g.onAudio) g.onAudio(m.HEAPU8.subarray(audioPtr, audioPtr + 4096 * 2));
      if (ev & 1) break;
    }
  };
  const keys = [['A', m._set_joyp_A], ['B', m._set_joyp_B], ['U', m._set_joyp_up], ['D', m._set_joyp_down],
                ['L', m._set_joyp_left], ['R', m._set_joyp_right], ['S', m._set_joyp_start], ['s', m._set_joyp_select]];
  g.keys = (s) => { for (const [k, set] of keys) set(e, s.includes(k) ? 1 : 0); };
  const sd = m._state_file_data_new(e);
  g.save = () => { m._emulator_write_state(e, sd); return Uint8Array.from(m.HEAPU8.subarray(m._get_file_data_ptr(sd), m._get_file_data_ptr(sd) + m._get_file_data_size(sd))); };
  g.load = (snap) => { m.HEAPU8.set(snap, m._get_file_data_ptr(sd)); m._emulator_read_state(e, sd); };
  // the menu: its lines (TRACK, CAR, RIVALS, MODE, ENGINE, COLOUR), then Start
  for (let i = 0; i < 8; i++) g.frame();
  const lines = [+(process.env.TRACK || 0), +(process.env.CAR || 0), +(process.env.LEVEL || 3), 0, +(process.env.ENGINE || 0), +(process.env.COLOUR || 0)];
  lines.forEach((v, i) => g.poke(sym.wTrack + i, v));
  g.keys('S'); g.frame(); g.frame(); g.frame(); g.keys('');
  return g;
}

function state(g) {
  const { rb, rw, sym } = g;
  return {
    s: (rb(sym.wS + 1) | (rb(sym.wS + 2) << 8)) + rb(sym.wS) / 256,
    a: (rw(sym.wA) << 16 >> 16) / 256, th: (rw(sym.wTheta + 1) << 16 >> 16) / 256,
    speed: rw(sym.wSpeed) / 256, health: rb(sym.wHealth), lap: rb(sym.wLap), place: rb(sym.wPlace),
    st: rb(sym.wState), boosts: rb(sym.wBoosts), boost: rb(sym.wBoost), curve: rb(sym.wCurve) << 24 >> 24,
    air: rb(sym.wAir), wall: rb(sym.wWall), charge: rb(sym.wCharge),
  };
}

// keys for a frame: steer towards `target` across the road; `mode` the throttle: 0 on, 1 coast, 2 brake (for the
// choice's first `len` frames, then on again); Up to fire a boost
function drive(st, c, i) {
  const want = Math.max(-c.lim, Math.min(c.lim, -(st.a - c.t) * c.gain));
  const m = i < c.len ? c.mode : 0;
  let k = m === 0 ? 'B' : m === 2 ? 'A' : '';
  if (st.th < want - 0.6) k += 'R';
  if (st.th > want + 0.6) k += 'L';
  if (c.fire && i < 3) k += 'U';
  return k;
}

const LAP = 16384;
const TARGETS = [-34, -22, -11, 0, 11, 22, 34];
const STEP = +(process.env.STEP || 8), HORIZON = +(process.env.HORIZON || 84);

async function plan(out, frames) {
  const g = await boot(process.env.ROM || path.join(FSUB2, 'build/fsub2.gb'));
  const keys = [];
  let target = 0;
  const along = (st) => st.lap * LAP + st.s;      // (wLap counts laps begun; s runs 0..16383 a lap)
  const t0 = Date.now();
  let f = 0;
  if (process.env.RESUME) {                       // RESUME=plan.json@frame: that plan's keys up to the frame, then plan on
    const [file, upto] = process.env.RESUME.split('@');
    outer: for (const [k, n] of JSON.parse(fs.readFileSync(file)).keys) for (let i = 0; i < n; i++) {
      if (f >= +upto) break outer;
      keys.push(k); g.keys(k); g.frame(); f++;
    }
    console.log('resumed at frame', f, JSON.stringify(state(g)));
  }
  for (; f < frames;) {
    const here = g.save();
    const st0 = state(g);
    if (st0.st === 2 || st0.st === 3) break;      // the flag (or out)
    const choices = [];
    for (const t of TARGETS) {
      const near = Math.abs(t - target) <= 12;
      choices.push({ t, mode: 0, len: 0, gain: 0.32, lim: 11 });
      if (near) {
        choices.push({ t, mode: 0, len: 0, gain: 0.5, lim: 22 });            // steer harder (a sharp bend)
        choices.push({ t, mode: 1, len: 12, gain: 0.5, lim: 22 });           // lift off
        choices.push({ t, mode: 2, len: 10, gain: 0.5, lim: 22 });           // brake (on a straight: charges a boost)
        if (st0.curve === 0) choices.push({ t, mode: 2, len: 18, gain: 0.32, lim: 11 });
        if (st0.boosts > 0 && st0.boost === 0) choices.push({ t, mode: 0, len: 0, gain: 0.32, lim: 11, fire: true });
      }
    }
    let best = null;
    for (const c of choices) {
      g.load(here);
      let lost = 0, hp = st0.health, walls = 0;
      for (let i = 0; i < HORIZON; i++) {
        const st = state(g);
        if (st.st === 2) break;
        g.keys(drive(st, c, i));
        g.frame();
        const h = g.rb(g.sym.wHealth);
        if (h < hp) lost += hp - h;
        hp = h;
        if (g.rb(g.sym.wWall)) walls++;
      }
      const st = state(g);
      let score = along(st) - along(st0) + st.speed * 40 - lost * 60 - walls * 2 - Math.abs(c.t - target) * 0.4 - st.place * +(process.env.PLACE_W || 120);
      if (st.st === 3) score -= 1e6;
      if (c.fire) score -= 40;                     // a boost is kept for where it gains most
      if (!best || score > best.score) best = { ...c, score };
    }
    g.load(here);
    target = best.t;
    for (let i = 0; i < STEP; i++, f++) {
      const st = state(g);
      const k = drive(st, best, i);
      keys.push(k);
      g.keys(k);
      g.frame();
    }
    if (f % 600 < STEP) {
      const st = state(g);
      console.log(`frame ${f}: lap ${st.lap} place ${st.place} speed ${st.speed.toFixed(2)} health ${st.health} boosts ${st.boosts} ` +
                  `(${((Date.now() - t0) / 1000).toFixed(0)} s)`);
    }
  }
  // past the flag: let the car roll, throttle off, for the finish to be seen
  for (let i = 0; i < 240; i++) keys.push('');
  const env = Object.fromEntries(['TRACK', 'CAR', 'LEVEL'].map((k) => [k, process.env[k] || '']));
  fs.writeFileSync(out, JSON.stringify({ env, keys: compress(keys) }));
  console.log(`planned ${keys.length} frames -> ${out}`);
}

function compress(keys) {           // runs: [[keys, count], ...]
  const out = [];
  for (const k of keys) {
    if (out.length && out[out.length - 1][0] === k) out[out.length - 1][1]++;
    else out.push([k, 1]);
  }
  return out;
}

async function play(inp, dir, colour) {
  const run = JSON.parse(fs.readFileSync(inp));
  for (const [k, v] of Object.entries(run.env)) if (v !== '') process.env[k] = v;
  process.env.COLOUR = String(colour || 0);
  fs.mkdirSync(dir, { recursive: true });
  const g = await boot(process.env.ROM || path.join(FSUB2, 'build/fsub2.gb'));
  const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', '160x144', '-r', '60',
                              '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'bgr0', path.join(dir, 'video.mkv')], { stdio: ['pipe', 'inherit', 'inherit'] });
  const pcm = [];
  g.onAudio = (buf) => pcm.push(Buffer.from(buf));
  const fb = g.m._get_frame_buffer_ptr(g.e);
  const states = [];
  let f = 0;
  for (const [k, n] of run.keys) {
    for (let i = 0; i < n; i++, f++) {
      g.keys(k);
      g.frame();
      const st = state(g);
      const seen = g.sym.wRivals ? [0, 1, 2, 3, 4, 5, 6].filter((r) => g.rb(g.sym.wRivals + 16 * r + 9)).length : 0;   // rivals in sight
      states.push({ f, k, ...st, seen, s: +st.s.toFixed(2), a: +st.a.toFixed(2), th: +st.th.toFixed(2), speed: +st.speed.toFixed(3) });
      if (!ff.stdin.write(Buffer.from(g.m.HEAPU8.subarray(fb, fb + 160 * 144 * 4)))) await new Promise((r) => ff.stdin.once('drain', r));
    }
  }
  ff.stdin.end();
  await new Promise((r) => ff.on('close', r));
  // unsigned 8-bit stereo at RATE, labelled 44100 (see RATE)
  const data = Buffer.concat(pcm);
  const hdr = Buffer.alloc(44);
  hdr.write('RIFF', 0); hdr.writeUInt32LE(36 + data.length, 4); hdr.write('WAVEfmt ', 8);
  hdr.writeUInt32LE(16, 16); hdr.writeUInt16LE(1, 20); hdr.writeUInt16LE(2, 22); hdr.writeUInt32LE(44100, 24);
  hdr.writeUInt32LE(44100 * 2, 28); hdr.writeUInt16LE(2, 32); hdr.writeUInt16LE(8, 34); hdr.write('data', 36); hdr.writeUInt32LE(data.length, 40);
  fs.writeFileSync(path.join(dir, 'audio.wav'), Buffer.concat([hdr, data]));
  fs.writeFileSync(path.join(dir, 'states.json'), JSON.stringify(states));
  const last = states[states.length - 1];
  const laps = [];
  for (let i = 1; i < states.length; i++) if (states[i].lap !== states[i - 1].lap) laps.push(i);
  console.log(`played ${f} frames: lap changes at ${laps.join(', ')}; final place ${last.place}, health ${last.health}, state ${last.st}`);
}


// The picture of one frame taken apart, for the video memory and livery figures: VRAM's two banks, OAM, the
// palettes, and the screen drawn again with each source of pixels altered (the pixels that change came from it):
// b0 / b1 = the background tiles of VRAM bank 0 / 1, spr = the sprite tiles ($8000-$87FF).
async function dump(inp, dir, at, colour) {
  const run = JSON.parse(fs.readFileSync(inp));
  for (const [k, v] of Object.entries(run.env)) if (v !== '') process.env[k] = v;
  process.env.COLOUR = String(colour || 0);
  fs.mkdirSync(dir, { recursive: true });
  const g = await boot(process.env.ROM || path.join(FSUB2, 'build/fsub2.gb'));
  const { m, e } = g;
  const rd = (a) => m._emulator_read_mem(e, a), wr = (a, v) => m._emulator_write_mem(e, a, v);
  const fb = m._get_frame_buffer_ptr(e);
  let f = 0;
  outer: for (const [k, n] of run.keys) for (let i = 0; i < n; i++, f++) {
    if (f === at - 1) break outer;
    g.keys(k); g.frame();
  }
  const keysAt = (ff) => { let c = 0; for (const [k, n] of run.keys) { if (ff < c + n) return k; c += n; } return ''; };
  const snap = g.save();
  const shot = (name, mod) => {
    g.load(snap);
    if (mod) mod();
    g.keys(keysAt(at - 1)); g.frame();
    fs.writeFileSync(path.join(dir, name + '.rgba'), Buffer.from(m.HEAPU8.subarray(fb, fb + 160 * 144 * 4)));
  };
  const vbk = rd(0xFF4F) & 1;
  const fill = (bank, a0, a1, v) => () => { wr(0xFF4F, bank); for (let a = a0; a < a1; a++) wr(a, v); wr(0xFF4F, vbk); };
  shot('screen');
  // (after the frame: the VRAM, OAM and palettes it was drawn from)
  const mem = (a0, a1) => Buffer.from(Array.from({ length: a1 - a0 }, (_, i) => rd(a0 + i)));
  for (const b of [0, 1]) { wr(0xFF4F, b); fs.writeFileSync(path.join(dir, 'vram' + b + '.bin'), mem(0x8000, 0xA000)); }
  wr(0xFF4F, vbk);
  fs.writeFileSync(path.join(dir, 'oam.bin'), mem(0xFE00, 0xFEA0));
  const pal = (idx, dat) => { const out = []; for (let i = 0; i < 64; i++) { wr(idx, i); out.push(rd(dat)); } return Buffer.from(out); };
  fs.writeFileSync(path.join(dir, 'bgpal.bin'), pal(0xFF68, 0xFF69));
  fs.writeFileSync(path.join(dir, 'obpal.bin'), pal(0xFF6A, 0xFF6B));
  for (const [name, mod] of [['b0', fill(0, 0x8800, 0x9800, 0xFF)], ['b0z', fill(0, 0x8800, 0x9800, 0x00)],
                             ['b1', fill(1, 0x8800, 0x9800, 0xFF)], ['b1z', fill(1, 0x8800, 0x9800, 0x00)],
                             ['spr', fill(0, 0x8000, 0x8800, 0xFF)], ['sprz', fill(0, 0x8000, 0x8800, 0x00)]]) shot(name, mod);
  g.load(snap); g.keys(keysAt(at - 1)); g.frame();
  fs.writeFileSync(path.join(dir, 'state.json'), JSON.stringify({ frame: at, colour, ...state(g),
    rivals: [0, 1, 2, 3, 4, 5, 6].map((i) => Array.from({ length: 16 }, (_, k) => g.rb(g.sym.wRivals + 16 * i + k))) }));
  console.log('dumped frame', at, '->', dir);
}

// The keys as the game used them: watched a line at a time, hKeys at each step of the game (hDriven counts them),
// so the demo is exact whether a picture takes one frame or more (the original Game Boy steps two or three a picture).
async function keysOf(inp, out) {
  const run = JSON.parse(fs.readFileSync(inp));
  for (const [k, v] of Object.entries(run.env)) if (v !== '') process.env[k] = v;
  process.env.COLOUR = '0';
  const g = await boot(process.env.ROM || path.join(FSUB2, 'build/fsub2.gb'));
  const { m, e } = g;
  let driven = g.rb(g.sym.hDriven);               // (Start clears it: steps already taken, on the grid, with no keys)
  const steps = new Array(driven).fill(0);
  for (const [k, n] of run.keys) {
    for (let i = 0; i < n; i++) {
      g.keys(k);
      for (;;) {
        const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 456);
        if (ev & 16) throw new Error('invalid opcode');
        const now = g.rb(g.sym.hDriven);
        for (; driven !== now; driven = (driven + 1) & 255) steps.push(g.rb(g.sym.hKeys));
        if (ev & 1) break;
      }
    }
  }
  const pairs = [];
  for (const v of steps) {
    const last = pairs[pairs.length - 1];
    if (last && last[0] === v && last[1] < 255) last[1]++;
    else pairs.push([v, 1]);
  }
  fs.writeFileSync(out, Buffer.from([...pairs.flat(), 0, 0]));
  console.log(`${steps.length} steps, ${pairs.length} runs -> ${out} (${pairs.length * 2 + 2} bytes)`);
}

(async () => {
  const [cmd, a, b, c, d] = process.argv.slice(2);
  if (cmd === 'keys') return keysOf(a, b);
  if (cmd === 'plan') await plan(a, +(b || 9000));
  else if (cmd === 'play') await play(a, b, +(c || 0));
  else if (cmd === 'dump') await dump(a, b, +c, +(d || 0));
  else { console.error('usage: node race.cjs plan OUT.json [FRAMES] | play IN.json DIR [COLOUR]'); process.exit(2); }
})().catch((err) => { console.error(err); process.exit(1); });
