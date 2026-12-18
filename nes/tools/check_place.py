#!/usr/bin/env python3
"""Where the cars are drawn (src/rivals.s: PlaceRivals, Project) against the Game Boy's
sprites, picture by picture.

The Game Boy's side is a capture (below; once check_rivals.py's): all its RAM where PlaceRivals is entered,
and its sprite table where the cars' sprites are done, with which rivals' leans were worked
out and whether the picture was "late" (its two tests of the screen's timing).

The NES's side is the RIVTEST build drawing a picture alone on request (test mode 3, tSteps 0).  For each picture, in
order from the race's start: the car (wS, wA, wTheta) and everything else PlaceRivals reads
is made the Game Boy's (every byte of wRivals but R_D, R_X and R_TURN, which are the
placing's own from picture to picture and are left as the NES had them; wOrder, hFrame,
hStepsN, the flight, the wheel, the wreck, the race's state), the two timing answers are
the Game Boy's, the NES draws its road and its cars, and every PutShape it asked for (the
shape, x, y, palette, lean: noted in tRivLog) is compared with the Game Boy's sprite for the
same car, mapped to the NES picture:

    x:  128 + 1.6 (x - 80), x the middle of the Game Boy's car
    y:  the car's ground line.  The Game Boy's sprite stands on row 48 + d (less its
        flight); that row is scanline 1.6 row - 0.8 here (line d' = 0.8 d begins at
        scanline 88 + 2 (d' - 6)).  The NES shape's ground scanline is its bottom row less
        what gen_rivals.py put under the line for its size (RIV_Y*).

They agree to within the rounding of the two projections: the two machines' road edges are
each their own renderer's (0.6 to 0.9 px from exact geometry each), a ground line here is two
scanlines, and a car's line is a rounded 13312 / z here, 16640 / z there.

usage: check_place.py [TRACK DRIVER LEVEL [FRAMES]]    (default: a set of five runs)
       options: --keep DIR, -v (every picture's cars), --png DIR (a picture every 50)
       check_place.py --prof [TRACK [FRAMES]]          what MoveRivals and PlaceRivals cost
"""
import json
import os
import re
import struct
import subprocess
import sys
import types
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
NESDIR = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

# ----------------------------------------------------------------------------------------
# The Game Boy's capture and the test build (once tools/check_rivals.py's, whose check of
# the rivals' logic is now the whole game's: tools/check_game.py)
# ----------------------------------------------------------------------------------------
GBDIR = os.environ.get("GBDIR", os.path.expanduser("~/dev/fsub/fsub2"))
TOOLS = os.environ.get("TOOLS", os.path.expanduser("~/dev/nes-tools"))
RAM = 128 + 8192

# ----------------------------------------------------------------------------------------
# The Game Boy's side: gbtrace.cjs's run (the same menu, drivers and energy top-up), with
# stops.  A record: type, a 16-bit argument, the frame, then (but for 'l') HRAM and
# work RAM.  m / x: MoveRivals entered / returned; i: InitRivals returned; p: PlaceRivals
# entered; o: the cars' sprites done (PlaceObjects entered; the argument is the next free
# sprite's address); l: Project works out a lean (the argument is hRi).
# ----------------------------------------------------------------------------------------
CAPTURE_JS = r"""
const fs = require('fs'), os = require('os'), path = require('path');
const GBDIR = process.env.GBDIR || path.join(os.homedir(), 'dev/fsub/fsub2');
const BINJGB = process.env.BINJGB || path.join(os.homedir(), 'dev/binjgb/out/Wasm');
const Binjgb = require(path.join(BINJGB, 'binjgb.js'));
function symbols(file) {
  const out = {};
  for (const line of fs.readFileSync(file, 'utf8').split('\n')) {
    const m = /^([0-9a-f]+):([0-9a-f]+) (\S+)/i.exec(line);
    if (m) out[m[3]] = [parseInt(m[1], 16), parseInt(m[2], 16)];
  }
  return out;
}
(async () => {
  const frames = +process.argv[2];
  const script = process.argv[3].split(',').filter(Boolean).map((p) => {
    const m = /^([A-Za-z]+):(\d+)-(\d+)$/.exec(p);
    if (!m) throw new Error('bad script item ' + p);
    return { key: m[1], from: +m[2], to: +m[3] };
  });
  const out = process.argv[4];
  const symb = symbols(path.join(GBDIR, 'build/dmg/fsub2.sym'));
  const sym = {};
  for (const k of Object.keys(symb)) sym[k] = symb[k][1];
  const rom = fs.readFileSync(path.join(GBDIR, 'build/dmg/fsub2.gb'));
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
  const bits = { A: 1, B: 2, s: 4, S: 8, R: 16, L: 32, U: 64, D: 128 };
  const wram = m._emulator_get_wram_ptr(e);
  const hram = m._emulator_get_hram_ptr(e);
  const rb = (a) => (a >= 0xFF80 ? m.HEAPU8[hram + a - 0xFF80] : m.HEAPU8[wram + a - 0xC000]);
  const rw = (a) => rb(a) | (rb(a + 1) << 8);
  // the stops: a routine's entry, or where its one call returns to
  // (binjgb is stepped an instruction at a time, and the address looked at: its breakpoints
  // are only in a build for rgbds-live)
  const banked = (name) => symb[name][1];
  const after = (name) => {
    const a = symb[name][1], hits = [];
    for (let i = 0; i < 0x8000 - 2; i++) if (rom[i] === 0xCD && rom[i + 1] === (a & 255) && rom[i + 2] === (a >> 8)) hits.push(i);
    if (hits.length !== 1) throw new Error(name + ' is called from ' + hits.length + ' places');
    if (hits[0] >= 0x4000) throw new Error(name + ' is not called from the home bank');
    return hits[0] + 3;
  };
  const stops = {};
  stops[banked('MoveRivals')] = 'm';
  stops[after('MoveRivals')] = 'x';
  stops[after('InitRivals')] = 'i';
  stops[banked('PlaceRivals')] = 'p';
  stops[banked('PlaceObjects')] = 'o';
  stops[banked('Project.leanTime')] = 'l';
  const fd = fs.openSync(out, 'w');
  const head = Buffer.alloc(7), counts = {};
  let frame = -1, lastType = '';
  const stop = (pc) => {
    const t = stops[pc];
    if (pc >= 0x4000 && rb(sym.hBank) !== symb.MoveRivals[0]) return;
    if (t !== 'l' && t === lastType) return;      // (an interrupt came just before it: seen twice)
    lastType = t;
    counts[t] = (counts[t] || 0) + 1;
    head[0] = t.charCodeAt(0);
    head.writeUInt16LE(t === 'o' ? m._emulator_get_DE(e) : t === 'l' ? rb(sym.hRi) : 0, 1);
    head.writeInt32LE(frame, 3);
    fs.writeSync(fd, head);
    if (t !== 'l') {
      fs.writeSync(fd, m.HEAPU8.subarray(hram, hram + 128));
      fs.writeSync(fd, m.HEAPU8.subarray(wram, wram + 8192));
    }
  };
  const frame1 = () => {
    for (;;) {
      const ev = m._emulator_run_until_f64(e, m._emulator_get_ticks_f64(e) + 1);
      if (ev & 16) throw new Error('invalid opcode');
      const pc = m._emulator_get_PC(e);
      if (stops[pc] !== undefined) stop(pc);
      if (ev & 1) break;
    }
  };
  for (let i = 0; i < 8; i++) frame1();
  const menu = {};
  { const at = sym.wTrack - 0xC000;
    const set = (i, name, dflt) => { menu[name] = +(process.env[name] || dflt); m.HEAPU8[wram + at + i] = menu[name]; };
    set(0, 'TRACK', 0); set(1, 'CAR', 0); set(2, 'LEVEL', 3); set(3, 'MODE', 0); set(4, 'ENGINE', 0); set(5, 'COLOUR', 0); }
  m._set_joyp_start(e, 1); frame1(); frame1(); frame1();
  m._set_joyp_start(e, 0);
  let rng = 12345, mood = 0;
  for (let f = 0; f < frames; f++) {
    frame = f;
    const held = {};
    const on = (name) => script.some((s) => s.key === name && f >= s.from && f <= s.to);
    for (const k of Object.keys(setters)) held[k] = on(k);
    const a = (rw(sym.wA) << 16 >> 16) / 256, th = (rw(sym.wTheta + 1) << 16 >> 16) / 256;
    const aim = (target, most, gain) => {
      const want = Math.max(-most, Math.min(most, -(a - target) * gain));
      held.B = true;
      if (th < want - 0.6) held.R = true;
      if (th > want + 0.6) held.L = true;
    };
    if (on('auto')) aim(0, 12, 0.35);
    if (on('left')) aim(-34, 12, 0.35);
    if (on('right')) aim(34, 12, 0.35);
    if (on('weave')) { held.B = true; held[(f >> 5) & 1 ? 'L' : 'R'] = true; }
    if (on('wall')) { held.B = true; held[(f >> 8) & 1 ? 'L' : 'R'] = true; }
    if (on('rand')) {
      rng = (rng * 1103515245 + 12345) >>> 0;
      if (f % 12 === 0) mood = (rng >>> 16) % 5;
      held.B = mood !== 4; held.A = mood === 4; held.L = mood === 1; held.R = mood === 2;
    }
    if (on('boost')) held.U = (f % 30) === 0;
    for (const k of Object.keys(setters)) setters[k](e, held[k] ? 1 : 0);
    for (const pk of (process.env.POKE || '').split(',').filter(Boolean)) {
      const mm = /^(\w+)(?:\+(\d+))?=(\d+)@(\d+)$/.exec(pk);
      if (mm && +mm[4] === f) m.HEAPU8[wram + sym[mm[1]] + +(mm[2] || 0) - 0xC000] = +mm[3];
    }
    if (!process.env.MORTAL) m.HEAPU8[wram + sym.wHealth - 0xC000] = 64;
    frame1();
  }
  fs.closeSync(fd);
  console.log(JSON.stringify({ frames, script: process.argv[3], menu, counts }));
})().catch((err) => { console.error(err); process.exit(1); });
"""


class Rec:
    """One stop of the Game Boy: .t its type, .arg, .f the frame; get() reads its RAM."""

    def __init__(self, cap, t, arg, f, at):
        self.cap, self.t, self.arg, self.f, self.at = cap, t, arg, f, at

    def bytes(self, name, n=1, off=0):
        a = (self.cap.sym[name] if isinstance(name, str) else name) + off
        base = self.at + (a - 0xFF80 if a >= 0xFF80 else 128 + a - 0xC000)
        return self.cap.data[base:base + n]

    def get(self, name, n=1, off=0):
        return int.from_bytes(self.bytes(name, n, off), "little")


class Capture:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        self.sym = {}
        for line in open(os.path.join(GBDIR, "build", "dmg", "fsub2.sym")):
            p = line.split()
            if len(p) == 2 and ":" in p[0]:
                self.sym[p[1]] = int(p[0].split(":")[1], 16)
        self.recs = []
        at = 0
        while at < len(self.data):
            t = chr(self.data[at])
            arg, f = struct.unpack_from("<Hi", self.data, at + 1)
            at += 7
            self.recs.append(Rec(self, t, arg, f, at))
            if t != "l":
                at += RAM

    def pictures(self):
        """The game's pictures: for each, its steps' (entry, return) pairs of MoveRivals,
        then what came with its drawing: PlaceRivals' entry, the hRi of every lean worked
        out, the cars' sprites done."""
        out, cur = [], None
        for r in self.recs:
            if r.t == "m":
                if cur is None or cur["place"] is not None or r.get("hSteps") == r.get("hStepsN"):
                    cur = {"steps": [], "place": None, "leans": [], "done": None}
                    out.append(cur)
                cur["steps"].append([r, None])
            elif r.t == "x" and cur:
                cur["steps"][-1][1] = r
            elif r.t == "p" and cur:
                cur["place"] = r
            elif r.t == "l" and cur and cur["place"] is not None and cur["done"] is None:
                cur["leans"].append(r.arg)
            elif r.t == "o" and cur:
                cur["done"] = r
        return [p for p in out if all(x is not None for _, x in p["steps"])]


def capture(path, frames, script, track=0, level=3, car=0, extra_env=None):
    """Run the Game Boy and write its stops to path."""
    js = os.path.join(os.path.dirname(path), "capture.cjs")
    with open(js, "w") as f:
        f.write(CAPTURE_JS)
    env = dict(os.environ, TRACK=str(track), LEVEL=str(level), CAR=str(car), GBDIR=GBDIR)
    env.update(extra_env or {})
    out = subprocess.run(["node", js, str(frames), script, path], env=env, check=True,
                         capture_output=True, text=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


# ----------------------------------------------------------------------------------------
# The NES's side
# ----------------------------------------------------------------------------------------
_BUILT = []


def build_test_rom(quiet=True):
    """The RIVTEST build -> build/rivtest/fsub.nes (and its labels); once a run of a check."""
    if not _BUILT:
        _BUILT.append(prof_build("rivtest", ["-DRIVTEST"], quiet))
    return _BUILT[0]


def start_nes(track):
    """The test ROM in a race on the track, drawing a picture alone on request (test mode 3,
    tSteps 0: src/main.s)."""
    from nesrun import Nes
    rom, lbl = build_test_rom()
    nes = Nes(rom)
    nes.labels(lbl)
    nes.start(wTrack=track, wColour=0, tMode=3, tSteps=0)
    return nes


def request(nes, most=30):
    """tReq = 1, and run until it is done."""
    done = nes.peek("tDone")
    nes.poke("tReq", 1)
    for _ in range(most):
        nes.run()
        if nes.peek("tDone") != done:
            return
    raise RuntimeError("the ROM did not answer a request")



cr = types.SimpleNamespace(capture=capture, Capture=Capture, start_nes=start_nes, request=request,
                           build_test_rom=build_test_rom, NESDIR=NESDIR, TOOLS=TOOLS)

XS = 1.6
GB_OFF = {16: 8, 12: 10, 8: 12, 4: 13}          # a sprite's top row to its ground line's row
GB_SIZE = {0: 16, 4: 12, 6: 8, 8: 4}            # by its (left) tile
PLACED = ("wS", 3), ("wA", 2), ("wTheta", 3), ("wOrder", 7), ("hFrame", 1), ("hStepsN", 1), \
    ("wAir", 1), ("wZ", 2), ("wState", 1), ("wStage", 2), ("wWall", 1), ("wDepart", 1), \
    ("wGone", 3), ("wBoom", 1), ("wBoomPick", 2), ("wCar", 1)


def tabs():
    """The numbers gen_rivals.py made, and the shapes' numbers."""
    c = {}
    for name in ("gen.inc", "rival_tabs.inc", "shapes.inc"):
        for line in open(os.path.join(HERE, "..", "build", name)):
            m = re.match(r"^(\w+) = (-?\d+)\s*$", line)
            if m:
                c[m.group(1)] = int(m.group(2))
    return c


def gb_cars(done):
    """The Game Boy's cars from its sprite table: [(kind, size, x, ground row, lean, flags)],
    kind 'rival' (the rivals' palette), 'own' (the player's: its car, or the car past the
    flag), 'wreck'."""
    base, end = done.cap.sym["wOam"], done.arg
    oam = done.bytes("wOam", end - base)
    out, i = [], 0
    while i + 4 <= len(oam):
        y, x, tile, fl = oam[i:i + 4]
        x -= 256 if x >= 208 else 0             # (a car half off the left of the screen)
        kind = "rival" if fl & 0x10 else "own"
        if 50 <= tile < 66:
            if y:
                out.append(("wreck", 16, x, y - 16 + 8, 0, fl))
            i += 8
            if done.get("wDepart"):             # (the place's letters, not a wreck)
                break
            continue
        if tile not in GB_SIZE:
            break
        size = GB_SIZE[tile]
        if size >= 12:
            y2 = oam[i + 4]
            lean = 1 if y > y2 else 2 if y2 > y else 0
            out.append((kind, size, x, min(y, y2) - 16 + GB_OFF[size], lean, fl))
            i += 8
        else:
            out.append((kind, size, x - 4, y - 16 + GB_OFF[size], 0, fl))
            i += 4
    return out


def nes_cars(nes, c):
    """The NES's, from the PutShape calls noted: [(kind, size, x, ground scanline, lean, pal)]."""
    n = nes.peek("tRivLogN")
    log = nes.peek("tRivLog", 6 * 20)
    hulls = [c["RIV_HULL"] * h for h in range(4)]                            # (a livery's copy
    sizes = {c["SH_RIV24"] + v + h: 24 for v in (0, c["RIV_A"], c["RIV_B"]) for h in hulls}  # too, any hull's)
    sizes.update({c[f"SH_RIV{n}"] + v + h: n for n in (18, 12, 6) for v in (0, c["RIV_A"], c["RIV_B"]) for h in hulls})
    under = {24: c["RIV_Y24"], 18: c["RIV_Y18"], 12: c["RIV_Y12"], 6: c["RIV_Y6"]}
    out = []
    for i in range(n):
        sh, xl, xh, y, pal, lean = log[6 * i:6 * i + 6]
        x = xl | xh << 8
        x -= 65536 if x >= 32768 else 0
        if sh in sizes:
            s = sizes[sh]
            out.append(("car", s, x, y - (under[s] - 76), lean, pal))
        elif c["SH_HERO"] <= sh < c["SH_HERO"] + 4:
            out.append(("hero", 24, x, y - (under[24] - 76), lean, pal))
        elif c["SH_WRECK"] <= sh < c["SH_WRECK"] + 8:
            out.append(("wreck", 24, x, y - (under[24] - 76), lean, pal))
        elif sh == c["SH_SHADOW"]:
            out.append(("shadow", 0, x, y, lean, pal))
    return out


def run(track, driver, level, frames, keep=None, verbose=False, png=None, stats=None):
    import tempfile
    tmp = keep or tempfile.mkdtemp(prefix="rivcap")
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, f"t{track}-{driver}-l{level}.cap")
    cr.capture(path, frames, f"{driver}:0-{frames}", track, level)
    cap = cr.Capture(path)
    pics = [p for p in cap.pictures() if p["place"] is not None and p["done"] is not None]
    c = tabs()
    nes = cr.start_nes(track)
    nes.poke("wLevel", level)
    st = stats if stats is not None else new_stats()
    gb_size_of = {16: 24, 12: 18, 8: 12, 4: 6}
    for pi, pic in enumerate(pics):
        p, done = pic["place"], pic["done"]
        for name, n in PLACED:
            nes.poke(name, *p.bytes(name, n))
        rec = p.bytes("wRivals", 112)
        for i, v in enumerate(rec):
            if i % 16 not in (9, 10, 14):       # (R_D, R_X, R_TURN: the NES's own)
                nes.poke("wRivals", v, off=i)
        nes.poke("tRivLate", done.get("hRlate"))
        nes.poke("tRivLean", sum(1 << i for i in set(pic["leans"]) if i < 7))
        cr.request(nes)
        if png and pi % 50 == 0:
            os.makedirs(png, exist_ok=True)
            nes.save(os.path.join(png, f"t{track}-{driver}-{pi:04}.png"))
        order = list(p.bytes("wOrder", 7))
        gb_shown = [r for r in order if done.get("wRivals", 1, r + 9)]
        nes_shown = [r for r in order if nes.peek("wRivals", off=r + 9)]
        gb, ne = gb_cars(done), nes_cars(nes, c)
        gb_riv = [g for g in gb if g[0] == "rival"]
        ne_riv = [e for e in ne if e[0] == "car"]
        ne_fin = None
        if len(ne_riv) == len(nes_shown) + 1:   # (the car past the flag is the last)
            ne_fin = ne_riv.pop()
        if len(gb_riv) != len(gb_shown) or len(ne_riv) != len(nes_shown):
            st["parse"] += 1
            if verbose:
                print(f"picture {pi}: {len(gb_riv)} Game Boy rival sprites for {len(gb_shown)} shown, "
                      f"{len(ne_riv)} NES shapes for {len(nes_shown)}")
            continue
        st["pictures"] += 1
        late = done.get("hRlate")
        st["late"] += late
        gbd, ned = dict(zip(gb_shown, gb_riv)), dict(zip(nes_shown, ne_riv))
        for r in order:
            g, e = gbd.get(r), ned.get(r)
            if g is None and e is None:
                continue
            if g is None or e is None:
                d_gb = done.get("wRivals", 1, r + 9)
                d_ne = nes.peek("wRivals", off=r + 9)
                st["only Game Boy" if e is None else "only NES"] += 1
                why = (g or e)
                st["only: where"][(("GB" if e is None else "NES"), why[1],
                                   "edge" if (g and not 8 <= g[2] < 152) or (e and not 12 <= e[2] < 244) else
                                   "far" if (g and d_gb <= 12) or (e and d_ne <= 10) else
                                   "near" if (g and d_gb >= 84) or (e and d_ne >= 66) else "mid")] += 1
                if verbose:
                    print(f"picture {pi} frame {p.f}: rival {r // 16} only on the "
                          f"{'Game Boy' if e is None else 'NES'}: {why} (lines {d_gb} / {d_ne})")
                continue
            dx = e[2] - (128 + XS * (g[2] - 80))
            dy = e[3] - (XS * g[3] - 0.8)
            st["cars"] += 1
            # the same car against the NES's own road: its fraction of the way between the
            # two edges RenderRoad left on its line, in exact arithmetic (where both are on
            # the screen, and the x was worked out in this picture)
            d_ne = nes.peek("wRivals", off=r + 9)
            y = d_ne - c["D_TOP"]
            el = nes.peek("spanLL", off=y) | nes.peek("spanLH", off=y) << 8
            er = nes.peek("spanRL", off=y) | nes.peek("spanRH", off=y) << 8
            fresh_x = not late and (d_ne >= c["RIV_D12"] or (p.get("hFrame") ^ order.index(r)) & 1 == 0)
            if el >> 8 == 3 and er >> 8 == 3 and fresh_x:
                a = rec[r + 5] - 256 if rec[r + 5] > 127 else rec[r + 5]
                frac = min(max((a + 52) / 104.0, 0), 255 / 256.0)
                st["dx own road"].append(e[2] - (el - 768 + frac * (er - el)))
            # ... and where the Game Boy had both of its edges on its screen
            dg = done.get("wRivals", 1, r + 9) & ~1
            gl, gr = done.get("wSpanL", 1, dg) - 48, done.get("wSpanR", 1, dg) - 48
            st["dx on screen" if 0 <= gl and gr <= 160 else "dx edge off"].append(dx)
            # ... and how the two roads themselves differ on the car's line (both machines'
            # edges on their screens): the left edges, the right, mapped the same way
            if 0 <= gl and gr <= 160 and el >> 8 == 3 and er >> 8 == 3:
                dl = el - 768 - (128 + XS * (gl - 80))
                dr = er - 768 - (128 + XS * (gr - 80))
                st["road"].append(dl)
                st["road"].append(dr)
                if fresh_x and (g[1] >= 8 or (p.get("hFrame") ^ order.index(r)) & 1 == 0):
                    st["dx road agrees" if max(abs(dl), abs(dr)) <= 2.5 else "dx road differs"].append(dx)
            st["dx"].append(dx)
            st["dy"].append(dy)
            st["dx by size"][g[1]].append(dx)
            st["size"][(g[1], e[1])] += 1
            st["lean"][(g[4], e[4]) if g[1] >= 12 and e[1] >= 18 else "small"] += 1
            st["pal"][(g[5] & 7, e[5])] += 1
            if verbose and (abs(dx) > 4 or abs(dy) > 3):
                print(f"picture {pi} frame {p.f}: rival {r // 16}: dx {dx:+.1f} dy {dy:+.1f}  "
                      f"Game Boy {g} NES {e} late {late}")
        # the player's car
        g_own = [g for g in gb if g[0] != "rival"]
        e_own = [e for e in ne if e[0] in ("hero", "wreck")] + ([ne_fin] if ne_fin else [])
        if p.get("wBoom"):
            st["wreck pictures"] += 1
            st["wreck shapes"][(len(g_own), len(e_own))] += 1
        elif len(g_own) == 1 and len(e_own) == 1:
            g, e = g_own[0], e_own[0]
            st["own"] += 1
            st["own dx"].append(e[2] - (128 + XS * (g[2] - 80)))
            st["own dy"].append(e[3] - (XS * g[3] - 0.8))
            st["own lean"][(g[4], e[4])] += 1
        elif g_own or e_own:
            st["own differs"] += 1
            if verbose:
                print(f"picture {pi} frame {p.f}: the player's car: Game Boy {g_own} NES {e_own}")
        st["shadow"][(bool(p.get("wAir")), sum(1 for e in ne if e[0] == "shadow"))] += 1
    if not keep:
        os.remove(path)
    return st


def new_stats():
    from collections import defaultdict
    return {"pictures": 0, "parse": 0, "late": 0, "cars": 0, "only Game Boy": 0, "only NES": 0,
            "only: where": Counter(), "dx": [], "dy": [],
            "dx own road": [], "dx on screen": [], "dx edge off": [],
            "road": [], "dx road agrees": [], "dx road differs": [], "dx by size": defaultdict(list),
            "size": Counter(), "lean": Counter(), "pal": Counter(), "own": 0, "own dx": [],
            "own dy": [], "own lean": Counter(), "own differs": 0, "wreck pictures": 0,
            "wreck shapes": Counter(), "shadow": Counter()}


def spread(name, v, unit):
    import numpy as np
    if not len(v):
        print(f"  {name}: none")
        return
    a = np.array(v)
    hist = Counter(int(round(x)) for x in v)
    print(f"  {name}: mean {a.mean():+.2f}, mean |.| {np.abs(a).mean():.2f}, 95% within "
          f"{np.percentile(np.abs(a), 95):.1f}, 99% within {np.percentile(np.abs(a), 99):.1f}, "
          f"worst {np.abs(a).max():.1f} {unit}")
    print("      " + "  ".join(f"{k:+d}: {hist[k]}" for k in sorted(hist)))


def report(st):
    print(f"check_place: {st['pictures']} pictures ({st['late']} late on the Game Boy, "
          f"{st['parse']} not read), {st['cars']} rivals on both screens; "
          f"only on the Game Boy {st['only Game Boy']}, only on the NES {st['only NES']}")
    print("  shown on one only, by (machine, its size, where):", dict(st["only: where"]))
    spread("x, NES - Game Boy mapped", st["dx"], "px")
    spread("   where the Game Boy's road has both edges on its screen", st["dx on screen"], "px")
    spread("   where one is off it", st["dx edge off"], "px")
    spread("x, NES against its own road's edges (exact arithmetic)", st["dx own road"], "px")
    spread("the road's edges on a car's line, NES - Game Boy mapped (both on both screens)", st["road"], "px")
    spread("   x where they agree to 2.5 px (and neither x is a picture old)", st["dx road agrees"], "px")
    spread("   x where they do not", st["dx road differs"], "px")
    for size in sorted(st["dx by size"], reverse=True):
        spread(f"   the Game Boy's {size} px car", st["dx by size"][size], "px")
    spread("ground scanline, NES - Game Boy mapped", st["dy"], "scanlines")
    print("  sizes (Game Boy px, NES px):", dict(sorted(st["size"].items())))
    print("  leans (Game Boy, NES):", dict(st["lean"]))
    print("  palettes (Game Boy livery, NES palette):", dict(sorted(st["pal"].items())))
    print(f"  the player's car: {st['own']} pictures compared, {st['own differs']} with a different "
          f"number of shapes; leans {dict(st['own lean'])}")
    spread("   its x", st["own dx"], "px")
    spread("   its ground scanline", st["own dy"], "scanlines")
    print(f"  wreck: {st['wreck pictures']} pictures, (Game Boy sprites, NES shapes) {dict(st['wreck shapes'])}; "
          f"shadow (in the air, shapes): {dict(st['shadow'])}")


# ----------------------------------------------------------------------------------------
# --prof: what the module costs.  The game as it runs (tools/prof.py's measure: the turns
# of the main loop's wait for the vertical blank, 14 cycles each, a picture), B held on a
# track, the seven rivals put back on their grid places every frame (40 to 280 units ahead:
# five drawn, the rest left out), in three builds: whole, PlaceRivals left out
# (-DRIV_NOPLACE), MoveRivals left out too (-DRIV_NOMOVE).
# ----------------------------------------------------------------------------------------
def prof_build(name, flags, quiet=True):
    """The ROM built with these assembler flags into build/NAME (the Makefile's OUT, AFLAGS)."""
    subprocess.run(["make", f"PY={sys.executable}", f"OUT=build/{name}", "AFLAGS=" + " ".join(flags)],
                   cwd=NESDIR, check=True, capture_output=quiet)
    out = os.path.join(NESDIR, "build", name)
    return os.path.join(out, "fsub.nes"), os.path.join(out, "fsub.lbl")


def prof_one(name, track, frames):
    import numpy as np
    from nesrun import Nes
    flags = {"whole": [], "noplace": ["-DRIV_NOPLACE"], "none": ["-DRIV_NOPLACE", "-DRIV_NOMOVE"]}[name]
    rom, lbl = prof_build("prof-" + name, flags)
    nes = Nes(rom)
    nes.labels(lbl)
    nes.poke("wLevel", 3)                       # (work RAM is not cleared at reset: the grid's level)
    nes.run(10)
    nes.poke("wTrack", track)
    nes.pad = 4
    nes.run(4)
    nes.pad = 1                                 # B: the stub Drive goes, 6 units a step
    nes.poke("wDs", 0, 6)
    grid = [(40 + 40 * r) for r in range(7)]
    idle, steps, shown = [], [], []
    last = nes.peek("tDone")
    for f in range(frames):
        for r in range(7):
            nes.poke("wRivals", 0, grid[r] & 255, grid[r] >> 8, off=16 * r)
        nes.run()
        d = nes.peek("tDone")
        if d != last:
            last = d
            idle.append((nes.peek("tIdle") | nes.peek("tIdle", off=1) << 8) * 14)
            steps.append(nes.peek("hStepsN"))
            shown.append(nes.peek("hShown"))
    idle, steps = np.array(idle[4:]), np.array(steps[4:])
    return idle[steps == 2].mean(), idle.min(), len(idle), float(np.mean(steps == 2)), float(np.mean(shown[4:]))


def prof(track, frames):
    import pickle
    import subprocess
    res = {}
    for name in ("whole", "noplace", "none"):
        out = subprocess.run([sys.executable, os.path.abspath(__file__), "--prof1", name, str(track), str(frames)],
                             capture_output=True)
        if out.returncode:
            print(out.stderr.decode()[-2000:])
            sys.exit(1)
        res[name] = pickle.loads(out.stdout)
        m, lo, n, two, shown = res[name]
        print(f"  {name:8}: {n} pictures ({100 * two:.0f}% of two frames), cycles to spare {m:.0f} on average, "
              f"{lo} at least; rivals drawn {shown:.1f}")
    print(f"prof (track {track}, two steps a picture): MoveRivals {res['none'][0] - res['noplace'][0]:.0f} cycles "
          f"a picture, PlaceRivals {res['noplace'][0] - res['whole'][0]:.0f} (with the placeholder shapes: "
          f"one sprite each)")


def main():
    if "--prof1" in sys.argv:
        import pickle
        i = sys.argv.index("--prof1")
        sys.stdout.buffer.write(pickle.dumps(prof_one(sys.argv[i + 1], int(sys.argv[i + 2]), int(sys.argv[i + 3]))))
        return
    if "--prof" in sys.argv:
        rest = [a for a in sys.argv[1:] if not a.startswith("-")]
        prof(int(rest[0]) if rest else 0, int(rest[1]) if len(rest) > 1 else 1200)
        return
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    keep = png = None
    for opt in ("--keep", "--png"):
        if opt in sys.argv:
            v = sys.argv[sys.argv.index(opt) + 1]
            args.remove(v)
            if opt == "--keep":
                keep = v
            else:
                png = v
    verbose = "-v" in sys.argv
    if args:
        st = run(int(args[0]), args[1], int(args[2]), int(args[3]) if len(args) > 3 else 1200,
                 keep, verbose, png)
        if "--pickle" in sys.argv:
            import pickle
            st["dx by size"] = dict(st["dx by size"])
            sys.stdout.buffer.write(pickle.dumps(st))
            return
    else:
        import pickle
        import subprocess
        st = new_stats()                        # (a process a run: the emulator's core is
        cr.build_test_rom()                     # loaded once in one)
        for track, driver, level in ((0, "auto", 3), (1, "weave", 4), (2, "wall", 2), (3, "auto", 5), (4, "weave", 3)):
            out = subprocess.run([sys.executable, os.path.abspath(__file__), str(track), driver, str(level),
                                  "1200", "--pickle"] + sys.argv[1:], capture_output=True)
            if out.returncode:
                print(out.stderr.decode()[-2000:])
                sys.exit(1)
            one = pickle.loads(out.stdout)
            print(f"  track {track} {driver} level {level}: {one['cars']} rivals compared in {one['pictures']} pictures")
            for k, v in one.items():
                if isinstance(v, dict) and not isinstance(v, Counter):
                    for kk, vv in v.items():
                        st[k][kk] += vv
                elif isinstance(v, Counter):
                    st[k].update(v)
                else:
                    st[k] += v
    report(st)


if __name__ == "__main__":
    main()
