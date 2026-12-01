// Where the time goes: sample the program counter while a driver laps the track.
// usage: node tools/prof.cjs [FRAMES] [SCRIPT]
const fs = require('fs');
const path = require('path');
const BINJGB = process.env.BINJGB || path.join(__dirname, '../../../binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
(async () => {
  const root = path.join(__dirname, '..');
  const frames = +(process.argv[2] || 1200);
  const syms = [];
  const sym = {};
  for (const line of fs.readFileSync(path.join(root, 'build/fsub2.sym'), 'utf8').split('\n')) {
    const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(line);
    if (!m) continue;
    sym[m[3]] = parseInt(m[2], 16);
    if (parseInt(m[1], 16) === 0 && !m[3].startsWith('w') && !m[3].startsWith('h')) syms.push([parseInt(m[2], 16), m[3]]);
  }
  syms.sort((a, b) => a[0] - b[0]);
  const rom = fs.readFileSync(path.join(root, 'build/fsub2.gb'));
  const wasm = fs.readFileSync(path.join(BINJGB, 'binjgb.wasm'));
  const m = await Binjgb({ instantiateWasm: (info, done) => { WebAssembly.instantiate(wasm, info).then((r) => done(r.instance)); return {}; } });
  const romPtr = m._malloc(rom.length);
  m.HEAPU8.set(rom, romPtr);
  const e = m._emulator_new_simple(romPtr, rom.length, 44100, 4096, 0);
  m._emulator_set_default_joypad_callback(e, m._joypad_new());
  const wram = m._emulator_get_wram_ptr(e);
  const rw = (a) => m.HEAPU8[wram + a - 0xC000] | (m.HEAPU8[wram + a + 1 - 0xC000] << 8);
  const counts = {};
  let total = 0, f = 0;
  const STEP = 97;
  while (f < frames) {
    const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + STEP);
    if (ev & 1) {
      f++;
      const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
      const want = Math.max(-12, Math.min(12, -a * 0.35));
      m._set_joyp_B(e, 1);
      m._set_joyp_right(e, th < want - 0.6 ? 1 : 0);
      m._set_joyp_left(e, th > want + 0.6 ? 1 : 0);
    }
    if (f < 30) continue;
    const pc = m._emulator_get_PC(e);
    let name = '?';
    if (pc >= 0x4000 && pc < 0x8000) name = 'ROMX';
    else { for (const [a, n] of syms) { if (a <= pc) name = n; else break; } }
    const top = name.split('.')[0] + (name.startsWith('DrawChain.') ? '.' + name.split('.')[1] : '');
    counts[top] = (counts[top] || 0) + 1;
    total++;
  }
  const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const perFrame = 35112;
  for (const [n, c] of rows) console.log(`${(100 * c / total).toFixed(1).padStart(5)}%  ${String(Math.round(perFrame * c / total)).padStart(6)} cyc/frame  ${n}`);
})();
