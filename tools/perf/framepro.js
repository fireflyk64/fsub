// Where every frame's CPU goes (PROF build: wLoopPart marks the main loop's part), and what
// the pictures that took 3 frames did differently.  node framepro.js ROOT FRAMES TRACK [JSON]
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], FRAMES = +process.argv[3], TRACK = +process.argv[4], JSONOUT = process.argv[5];
vm.runInThisContext(fs.readFileSync(ROOT + '/web/binjgb.js', 'utf8') + '\nglobalThis.Binjgb = Binjgb;');
const sym = {};
for (const l of fs.readFileSync(ROOT + '/fzero.sym', 'utf8').split('\n')) { const m = l.match(/^([0-9a-f]+):([0-9a-f]{4}) ([\w.]+)$/i); if (m) sym[m[3]] = parseInt(m[2], 16); }
const vblFns = ['SetBgPaletteN', 'SkyPalette', 'MapPixel', 'CopyObjPalettes'].map(n => sym[n]);
const vblEnd = sym.EntryPoint;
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
  const STEP = 70224 / 616;           // a quarter line (dots); 57 M-cycles in double speed
  const frames = [], stream = []; let cur = null, lastLy = rd(0xff44);
  const s16 = v => (v << 16) >> 16;
  let lastGen = rd(sym.wRoadGen), genAll = 0, lastFront = rd(sym.hFront), lastHF = rd(sym.hFrame), midFront = rd(sym.hFront);
  for (let k = 0; frames.length < FRAMES; k++) {
    if (k % 616 === 0) {
      const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
      const DRV = process.env.DRV || 'center', fr = k / 616;
      let want = Math.max(-16, Math.min(16, -x / 4)), L, R;
      if (DRV === 'weave') { want = 30 * Math.sin(fr / 45); }                      // swing to the cone both ways, walls and all
      if (DRV === 'weave2') { want = Math.max(-26, Math.min(26, -x / 2 + 22 * Math.sin(fr / 25))); }   // quick swings about the middle
      L = fac > want + 1 ? 1 : 0; R = fac < want - 1 ? 1 : 0;
      if (DRV === 'left') { L = 1; R = 0; }
      if (DRV === 'rand') { if (fr % 20 === 0) globalThis.rk = (globalThis.rs = ((globalThis.rs || 12345) * 1103515245 + 12345) >>> 0) >>> 16 & 3; L = globalThis.rk === 1 ? 1 : 0; R = globalThis.rk === 2 ? 1 : 0; }
      m._set_joyp_left(e, L); m._set_joyp_right(e, R);
    }
    ticks += STEP; for (;;) { if (m._emulator_run_until_f64(e, ticks) & 4) break; }
    const ly = rd(0xff44);
    if (ly === 144 && lastLy !== 144) {             // a video frame ends: VBlank
      const hf = rd(sym.hFrame);
      if (cur) { cur.shown = midFront !== lastFront; cur.lag = ((hf - lastHF) & 255) !== 1; frames.push(cur); lastFront = midFront; }
      lastHF = hf;
      cur = { c: {}, gens: 0, facing: s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256, nv: rd(sym.wRNV) };
    }
    if (ly === 60 && lastLy !== 60) midFront = rd(sym.hFront);   // (what the next frame shows: the flip is long done)
    lastLy = ly;
    if (!cur) continue;
    const g8 = rd(sym.wRoadGen); if (g8 !== lastGen) { cur.gens += (g8 - lastGen) & 255; genAll += (g8 - lastGen) & 255; lastGen = g8; }
    const g = genAll;
    const pc = m._emulator_get_PC(e);
    let cat;
    if (pc >= 0x40 && pc < 0x48) cat = 'vbl';
    else if (pc >= 0x48 && pc < 0x100) cat = 'stat';
    else if (pc >= 0xff80) cat = 'vbl';
    else if (pc >= sym.VBlankISR && pc < vblEnd) cat = 'vbl';
    else if (vblFns.some(a => pc >= a && pc < a + 40)) cat = 'vbl';
    else {
      const part = rd(sym.wLoopPart);
      cat = ['wait', 'drive', 'lines', 'road', 'sprites', 'misc', 'music', 'late'][part] || 'p' + part;
      if (part === 3 || part === 7) {
        if (pc >= sym['Render.toGround'] && pc < sym['Render.pastGround']) cat = 'spin';
        else cat += rd(sym.wRPhase);
      }
    }
    cur.c[cat] = (cur.c[cat] || 0) + 1;
    stream.push([frames.length, cat, g]);
  }
  // displayed pictures: runs of frames ending in a frame whose end shows a new one
  const pics = []; let run = [];
  for (const f of frames) { run.push(f); if (f.shown) { pics.push(run); run = []; } }
  pics.shift();
  const CY = 57;
  const sum = (fs_) => { const o = {}; for (const f of fs_) for (const [k, v] of Object.entries(f.c)) o[k] = (o[k] || 0) + v * CY; return o; };
  const groups = {};
  for (const p of pics) { const n = p.length; (groups[n] = groups[n] || []).push(p); }
  const cats = [...new Set(frames.flatMap(f => Object.keys(f.c)))].sort();
  console.log(`track ${TRACK}: ${frames.length} frames, ${pics.length} pictures shown: ` + Object.entries(groups).map(([n, ps]) => `${ps.length} x ${n} frames`).join(', ') + `; main loop missed a frame: ${frames.filter(f => f.lag).length}`);
  console.log('cycles per picture, by part (averages)');
  console.log('frames'.padEnd(8) + cats.map(c => c.padStart(8)).join(''));
  for (const [n, ps] of Object.entries(groups)) {
    const tot = {}; for (const p of ps) { const s = sum(p); for (const c of cats) tot[c] = (tot[c] || 0) + (s[c] || 0); }
    console.log(String(n).padEnd(8) + cats.map(c => String(Math.round(tot[c] / ps.length)).padStart(8)).join(''));
  }
  // per picture (by the finished-picture count): its road work by phase, the waiting while it
  // was the one being made, the frame it started and finished in
  const work = {};
  for (const [fi, cat, g] of stream) {
    const w = work[g] = work[g] || { by: {}, first: fi, last: fi };
    w.last = fi;
    if (/^(road|late)\d$/.test(cat)) { const ph = 'ph' + cat.slice(-1); w.by[ph] = (w.by[ph] || 0) + CY; }
    else if (cat === 'wait' || cat === 'spin') w.by[cat] = (w.by[cat] || 0) + CY;
  }
  const gs = Object.keys(work).map(Number).sort((a, b) => a - b).slice(1, -1);
  const total = w => ['ph0', 'ph1', 'ph2', 'ph3', 'ph4'].reduce((a, k) => a + (w.by[k] || 0), 0);
  const tots = gs.map(g => total(work[g])).sort((a, b) => a - b);
  const pct = q => tots[Math.floor(q * (tots.length - 1))];
  console.log(`road work per picture (cycles): median ${pct(0.5)}  p75 ${pct(0.75)}  p90 ${pct(0.9)}  p97 ${pct(0.97)}  max ${tots[tots.length - 1]}`);
  // the frames between shows, matched to pictures in order
  const intervals = pics.map(p => p.length);
  if (JSONOUT) fs.writeFileSync(JSONOUT, JSON.stringify({ frames, pics: intervals, work: gs.map(g => ({ g, ...work[g] })) }));
})();
