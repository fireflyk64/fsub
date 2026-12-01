// How evenly the pictures move: for every picture shown, the frame its moment is from (hFrame
// at Setup) and the frame it is first on screen.  node even.js ROOT FRAMES TRACK   (DRV=...)
const fs = require('fs'), vm = require('vm');
const ROOT = process.argv[2], FRAMES = +process.argv[3], TRACK = +process.argv[4];
vm.runInThisContext(fs.readFileSync(ROOT + '/web/binjgb.js', 'utf8') + '\nglobalThis.Binjgb = Binjgb;');
const sym = {};
for (const l of fs.readFileSync(ROOT + '/fzero.sym', 'utf8').split('\n')) { const m = l.match(/^([0-9a-f]+):([0-9a-f]{4}) ([\w.]+)$/i); if (m) sym[m[3]] = parseInt(m[2], 16); }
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
  const pos = () => rd(sym.hPos) | rd(sym.hPos + 1) << 8 | rd(sym.hPos + 2) << 16;
  const picPos = a => rd(a) | rd(a + 1) << 8 | rd(a + 2) << 16;
  let nframe = 0, lastLy = rd(0xff44), lastPhase = rd(sym.wRPhase), lastGen = rd(sym.wRoadGen), lastFront = rd(sym.hFront);
  let trimN = 0, cutN = 0, lastT = rd(sym.wRTrimN), lastU = rd(sym.wRCutN); let lastBegun, making = null, specN = 0, specBad = 0, lastSN = rd(sym.wRSpecN), lastSB = rd(sym.wRSpecBad); const truePos = {}, trueFac = {}; let nspec0 = 0; const done = [], shown = []; const posAt = {};
  for (let k = 0; nframe < FRAMES; k++) {
    if (k % 616 === 0) {
      const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
      const DRV = process.env.DRV || 'center', fr = k / 616;
      let want = Math.max(-16, Math.min(16, -x / 4)), L, R;
      if (DRV === 'weave') { want = 30 * Math.sin(fr / 45); }
      if (DRV === 'weave2') { want = Math.max(-26, Math.min(26, -x / 2 + 22 * Math.sin(fr / 25))); }
      L = fac > want + 1 ? 1 : 0; R = fac < want - 1 ? 1 : 0;
      m._set_joyp_left(e, L); m._set_joyp_right(e, R);
    }
    ticks += STEP; for (;;) { if (m._emulator_run_until_f64(e, ticks) & 4) break; }
    const ly = rd(0xff44);
    if (ly === 144 && lastLy !== 144) nframe++;
    if (ly === 100 && lastLy !== 100) { truePos[nframe] = pos(); trueFac[nframe] = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8); }
    if (ly === 60 && lastLy !== 60) {          // mid-frame: what is on screen, and where the car truly is
      posAt[nframe] = pos();
      const f = rd(sym.hFront);
      if (f !== lastFront) { lastFront = f; const p = done.shift(); if (p) { p.show = nframe; shown.push(p); } }
    }
    lastLy = ly;
    const ph = rd(sym.wRPhase);
    if (ph !== lastPhase) { if (lastPhase === 0 && ph !== 0) making = { begun: nframe, begunLy: ly, redo: lastBegun === undefined ? 0 : 1, last: rd(sym.wRLastShow), hf: rd(sym.hFrame), held: rd(sym.wRHeld), mpos: picPos(sym.wRPicPos), fac: s16(rd(sym.wRMom + 6) | rd(sym.wRMom + 7) << 8) }; lastPhase = ph; }
    { const t = rd(sym.wRTrimN), u = rd(sym.wRCutN); trimN += (t - lastT) & 255; cutN += (u - lastU) & 255; lastT = t; lastU = u; }
    { const a = rd(sym.wRSpecN), b = rd(sym.wRSpecBad); specN += (a - lastSN) & 255; specBad += (b - lastSB) & 255; lastSN = a; lastSB = b; }
    const g = rd(sym.wRoadGen);
    if (g !== lastGen) { lastGen = g; if (making) { making.fin = nframe; making.finLy = ly; making.nv = rd(sym.wRNV); making.pre = rd(sym.wRPre); done.push(making); } making = null; lastBegun = undefined; }
    if (making) lastBegun = 1;
  }
  // per shown picture: frames on screen (to the next), moment step, latency (frames from moment to first shown)
  const hist = (xs) => { const h = {}; for (const x of xs) h[x] = (h[x] || 0) + 1; return Object.entries(h).sort((a, b) => a[0] - b[0]).map(([k, v]) => `${k}:${v}`).join(' '); };
  // each picture's moment as a (fractional) frame: where its place lies among the car's true places
  for (const p of shown) {
    let f = p.begun - 4; while (truePos[f + 1] !== undefined && truePos[f + 1] <= p.mpos) f++;
    const a = truePos[f], b = truePos[f + 1];
    p.moment = (a === undefined) ? p.begun : (b === undefined || b === a) ? f : Math.round((f + (p.mpos - a) / (b - a)) * 4) / 4;
    p.facErr = trueFac[Math.round(p.moment)] === undefined ? 0 : p.fac - trueFac[Math.round(p.moment)];
  }
  const facBad = shown.filter(p => Math.abs(p.facErr) > 24).length;
  const lat = shown.map(p => p.show - p.moment), dm = [], ds = [], dpos = [], err = [];
  for (let i = 1; i < shown.length; i++) {
    dm.push(shown[i].moment - shown[i - 1].moment); ds.push(shown[i].show - shown[i - 1].show);
    // how far the picture's place is behind the car's true place when it goes up, in frames of travel at that speed
    const sp = (posAt[shown[i].show] - posAt[shown[i].show - 1]) || 1;
    err.push(Math.round(((posAt[shown[i].show] - shown[i].mpos) / sp) * 2) / 2);
    dpos.push(Math.round(((shown[i].mpos - shown[i - 1].mpos) / sp) * 2) / 2);
  }
  if (process.env.LATE) for (let i = 2; i < shown.length; i++) if (shown[i].show - shown[i - 1].show > 2 || process.env.LATE === 'all') {
    for (const p of shown.slice(i - 2, i + 2)) console.log(`   ${p === shown[i] ? '>' : ' '} begun ${p.begun} ly ${p.begunLy} (d ${((p.last + 2 + (p.held ? 2 : 0) - 2 - p.hf) << 24) >> 24}${p.redo ? ' redo' : ''}) fin ${p.fin} ly ${p.finLy} shown ${p.show} nv ${p.nv} pre ${p.pre}`);
    console.log();
  }
  const uneven = dm.filter((d, i) => d !== ds[i]).length;
  console.log(`track ${TRACK} ${process.env.DRV || 'center'}: ${shown.length} shown | frames on screen ${hist(ds)} | moment steps ${hist(dm)} | lag (frames) ${hist(lat)} | steps unlike their time on screen: ${uneven} (${(100 * uneven / dm.length).toFixed(0)}%) | facing unlike that frame's: ${facBad} | guesses ${specN} out ${specBad} | walks cut short ${trimN}, of them road ends ${cutN}`);
})();
