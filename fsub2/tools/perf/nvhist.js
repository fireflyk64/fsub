// How many vertices the pictures of the road get: node nvhist.js ROOT TRACK FRAMES
// A weaving driver; at every new picture, the cap (wRCap) and whether the walk went as far as
// it wanted (wRFar) or was stopped at the cap.  The share of "far" pictures is the share drawn
// to their full distance.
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
  wr(sym.hTrackNo, TRACK); wr(sym.hLevel, process.env.LEVEL ? +process.env.LEVEL : 3); wr(sym.wMenuDirty, 1);
  for (let i = 0; i < 4; i++) frame();
  m._set_joyp_start(e, 1); for (let i = 0; i < 4; i++) frame(); m._set_joyp_start(e, 0);
  for (let i = 0; i < 20; i++) frame(); m._set_joyp_B(e, 1);
  for (let i = 0; i < 600 && rd(sym.hCount) !== 0; i++) frame();
  const s16 = v => (v << 16) >> 16, cap = {}, nv = {}, seq = []; let pics = 0, far = 0, late = 0, front = rd(sym.hFront), since = 0;
  const cut0 = rd(sym.wRCutN), fall0 = rd(sym.wRFallN);
  for (let fr = 0; fr < FRAMES; fr++) {
    const x = s16(rd(sym.hX) | rd(sym.hX + 1) << 8) / 256, fac = s16(rd(sym.wFacing) | rd(sym.wFacing + 1) << 8) / 256;
    const want = Math.max(-26, Math.min(26, -x / 2 + 22 * Math.sin(fr / 25)));
    m._set_joyp_left(e, fac > want + 1 ? 1 : 0); m._set_joyp_right(e, fac < want - 1 ? 1 : 0);
    frame(); since++;
    if (rd(sym.hFront) !== front) {
      front = rd(sym.hFront); pics++; if (since > 2) late++; since = 0;
      const c = rd(sym.wRCap), n = rd(sym.wRNV) - rd(sym.wRRunOn);
      seq.push(c + '' + n + (rd(sym.wRFar) ? 'f' : '-')); cap[c] = (cap[c] || 0) + 1; nv[n] = (nv[n] || 0) + 1; if (rd(sym.wRFar)) far++;
    }
  }
  const h = o => Object.keys(o).sort((a, b) => a - b).map(k => `${k}:${o[k]}`).join(' ');
  if (process.env.SEQ) console.log(seq.join(' '));   // per picture: cap, vertices, f = went as far as it wanted
  console.log(`track ${TRACK}: ${pics} pictures, ${late} late; to full distance ${(100 * far / pics).toFixed(0)}%; cap came down ${(rd(sym.wRFallN) - fall0) & 255} times; vertices ${h(nv)}; cap ${h(cap)}`);
})();
