// same.py's other half: the ROM through web/mesen.wasm with the presses on stdin (JSON: a
// [pad1, pad2] for each frame); prints the md5 of every 50th picture as RGB bytes.
//   node same.mjs WEB_DIR ROM < presses.json
import fs from "node:fs";
import crypto from "node:crypto";
import { createRequire } from "node:module";
const [webDir, romPath] = process.argv.slice(2);
const Mesen = createRequire(import.meta.url)(webDir + "/mesen.js");
const m = await Mesen();
m._nes_init(48000);
const set = (k, v) => m._nes_var(m.stringToNewUTF8(k), m.stringToNewUTF8(v));
set("mesen_ramstate", "All 0s (Default)"); set("mesen_ntsc_filter", "Disabled");   // (as tools/nesrun.py)
const rom = fs.readFileSync(romPath), p = m._malloc(rom.length);
m.HEAPU8.set(rom, p);
if (!m._nes_load(p, rom.length)) throw new Error("the core refused " + romPath);
const presses = JSON.parse(fs.readFileSync(0, "utf8")), out = [];
presses.forEach(([a, b], f) => {
  m._nes_pad(0, a); m._nes_pad(1, b); m._nes_frame(); m._nes_audio_take();
  if (f % 50 === 49) {
    const w = m._nes_fb_w(), h = m._nes_fb_h(), fb = new Uint8Array(m.HEAPU8.buffer, m._nes_fb(), w * h * 4), rgb = Buffer.alloc(w * h * 3);
    for (let i = 0; i < w * h; i++) { rgb[i * 3] = fb[i * 4]; rgb[i * 3 + 1] = fb[i * 4 + 1]; rgb[i * 3 + 2] = fb[i * 4 + 2]; }
    out.push(crypto.createHash("md5").update(rgb).digest("hex"));
  }
});
console.log(out.join("\n"));
