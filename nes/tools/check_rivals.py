#!/usr/bin/env python3
"""The rivals' logic (src/rivals.s: InitRivals, MoveRivals) against the Game Boy's, step by
step.

The Game Boy's side is the original Game Boy's build run in binjgb with gbtrace.cjs's
scripted drivers, but stopped at the routines themselves, because a picture's two or three
steps are made in one burst and the RAM at a frame's end (gbtrace's trace) does not show
what a step in the middle read: all its RAM is written out where MoveRivals is entered and
where it returns, where InitRivals returns, and (for check_place.py) where PlaceRivals is
entered and where the cars' sprites are done.

The NES's side is the ROM's logic test mode (tMode = 2: tKeys, tNew, tSteps, tReq) in the
RIVTEST build of the ROM (built here into build/rivtest), which is the same code with one
call at MoveRivals' entry that puts in bytes listed for that step.  For each picture:

  * the Game Boy's keys and number of steps;
  * before each step, every byte the rivals' logic reads that another module owns is made
    what the Game Boy's MoveRivals found at that step.  For what MoveRivals itself also
    writes (wShove, wRailCool, wSpeed) that is only done where the Game Boy's value at a
    step's entry is not what its MoveRivals left the step before: where another module
    wrote it.  wS and wA are put in at every step (the stub Drive of this tree moves them);
  * the four fields of a record that PlaceRivals writes (R_D, R_X, R_TURN, R_HOP) are the
    picture's, not the logic's: they are put in from the Game Boy at a picture's first step
    (R_D and R_X are in the Game Boy's screen units and are never read by the logic);
  * nothing else of the module is ever put in after InitRivals: it runs on its own;
  * after the picture's last step everything is compared with the Game Boy's at its last
    MoveRivals' return: every byte of wRivals, wOrder, wRivCap, wShove, wDsAcc, wDsUse,
    hSortAt, and what the logic writes of others': wA, wSpeed, wRailCool; and the calls of
    Sfx and Damage (stubs that count) with the bumps the Game Boy had.

A difference is printed with its picture and the byte, and the NES is then made the Game
Boy's again so that one cause is one line.

usage: check_rivals.py                     the whole set: tracks 0..4 x auto, weave, wall,
                                           2,400 frames each, LEVEL 0..4 over them
       check_rivals.py TRACK DRIVER LEVEL [FRAMES]     one run
       options: --keep DIR (keep the captures there), -v
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NESDIR = os.path.join(HERE, "..")
sys.path.insert(0, HERE)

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
    out = os.path.join(NESDIR, "build", "rivtest")
    if _BUILT:
        return _BUILT[0]
    import glob
    rom = os.path.join(out, "fsub.nes")
    srcs = glob.glob(os.path.join(NESDIR, "src", "*")) + glob.glob(os.path.join(NESDIR, "build", "*.inc")) \
        + [os.path.join(HERE, "gen_rivals.py"), os.path.join(GBDIR, "src", "rivals.asm")]
    if os.path.exists(rom) and os.path.getmtime(rom) > max(os.path.getmtime(f) for f in srcs):
        _BUILT.append((rom, os.path.join(out, "fsub.lbl")))
        return _BUILT[0]
    os.makedirs(out, exist_ok=True)
    py = sys.executable
    run = lambda *a: subprocess.run(a, cwd=NESDIR, check=True, capture_output=quiet)
    run("make", f"PY={py}", "build/gen.inc", "build/shapes.inc", "build/rival_tabs.inc")
    ca65 = os.environ.get("CA65", os.path.join(TOOLS, "cc65/bin/ca65"))
    ld65 = os.environ.get("LD65", os.path.join(TOOLS, "cc65/bin/ld65"))
    run(ca65, "-g", "-DRIVTEST", "-I", "build", "-I", "src", "-o", "build/rivtest/main.o", "src/main.s")
    run(ld65, "-C", "nes.cfg", "-o", "build/rivtest/fixed.bin", "-Ln", "build/rivtest/fsub.lbl",
        "build/rivtest/main.o")
    run(py, "tools/pack.py", "build/rivtest/fsub.nes", "build/data.prg", "build/chr.bin",
        "build/rivtest/fixed.bin", "build/rivtest/fixed.bin.game")
    _BUILT.append((os.path.join(out, "fsub.nes"), os.path.join(out, "fsub.lbl")))
    return _BUILT[0]


def start_nes(track):
    """The test ROM, on a track, waiting for requests."""
    from nesrun import Nes
    rom, lbl = build_test_rom()
    nes = Nes(rom)
    nes.labels(lbl)
    nes.run(10)
    nes.poke("tMode", 1)
    nes.poke("wTrack", track)
    request(nes)                                # (loads the track)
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


R_NAMES = ("FRAC LO HI SKILL STUN A AIM PAL PACE D X LAPS SLOW HOP TURN FLAG").split()
R_PLACED = (9, 10, 13, 14)                      # R_D, R_X, R_HOP, R_TURN: PlaceRivals writes them
# (name, bytes): what the logic reads of other modules
FOREIGN = (("wS", 3), ("wA", 2), ("wSpeed", 2), ("wDs", 2), ("wState", 1), ("wAir", 1),
           ("wGapChunk", 1), ("wRailCool", 1), ("wLevel", 1), ("hFrame", 1), ("wShove", 2))
SHARED = ("wSpeed", "wRailCool", "wShove")      # ... that MoveRivals writes too
ALWAYS = ("wS", "wA")                           # ... that this tree's stub Drive moves
OWN = (("wRivals", 112), ("wOrder", 7), ("wRivCap", 1), ("wDsAcc", 2), ("wDsUse", 2), ("hSortAt", 1))
COMPARED = OWN + (("wShove", 2), ("wA", 2), ("wSpeed", 2), ("wRailCool", 1))
TIN_MAX = 40


def byte_name(name, i):
    if name == "wRivals":
        return f"rival {i // 16} R_{R_NAMES[i % 16]}"
    return name if i == 0 else f"{name}+{i}"


def check_run(track, driver, level, frames, keep=None, verbose=False):
    tmp = keep or tempfile.mkdtemp(prefix="rivcap")
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, f"t{track}-{driver}-l{level}.cap")
    info = capture(path, frames, f"{driver}:0-{frames}", track, level)
    cap = Capture(path)
    pics = cap.pictures()
    nes = start_nes(track)
    diffs, notes = [], {"steps": 0, "bumps": 0, "outside": 0, "long": 0, "put in mid-picture": 0}

    # the track's tables by chunk are the same ones?
    first = pics[0]["steps"][0][0]
    for name in ("wPaceTab", "wThings", "wCurve3"):
        if nes.peek(name, 64) != first.bytes(name, 64):
            diffs.append(f"{name}: the track's table is not the Game Boy's")
    # the grid
    init = [r for r in cap.recs if r.t == "i"][0]
    nes.poke("tMode", 2)
    nes.poke("wLevel", level)
    nes.poke("tRivCmd", 1)
    nes.poke("tKeys", 0)
    nes.poke("tNew", 0)
    nes.poke("tSteps", 1)
    request(nes)
    for name, n in OWN:
        got, want = nes.peek(name, n) if n > 1 else bytes([nes.peek(name)]), init.bytes(name, n)
        for i in range(n):
            if got[i] != want[i]:
                diffs.append(f"InitRivals: {byte_name(name, i)}: {got[i]} for {want[i]}")
                nes.poke(name, want[i], off=i)

    def put(name, value, off=0):
        nes.poke(name, value, off=off)

    last = init                                 # the Game Boy as MoveRivals last left it
    sfx0, dmg0 = nes.peek("tRivSfx"), nes.peek("tRivDmg")
    for pi, pic in enumerate(pics):
        steps = pic["steps"]
        e1 = steps[0][0]
        n = e1.get("hStepsN")
        if n != len(steps) or n > 4:
            notes["long"] += 1                  # (cut by the trace's end, or over four steps)
            last = steps[-1][1]
            for name, size in OWN:              # start again from the Game Boy's
                for i, v in enumerate(last.bytes(name, size)):
                    put(name, v, off=i)
            continue
        lists = [[] for _ in range(4)]
        for k, (ent, _) in enumerate(steps):
            # another module wrote one of ours?  (PlaceRivals does: its four fields)
            for name, size in OWN:
                was, now = last.bytes(name, size), ent.bytes(name, size)
                for i in range(size):
                    if was[i] != now[i]:
                        if not (name == "wRivals" and i % 16 in R_PLACED):
                            notes["outside"] += 1
                            if verbose:
                                print(f"  picture {pi} step {k + 1}: {byte_name(name, i)} written outside: {was[i]} -> {now[i]}")
                        if k == 0:
                            put(name, now[i], off=i)
                        else:
                            lists[k].append((name, i, now[i]))
            for name, size in FOREIGN:
                was, now = last.bytes(name, size), ent.bytes(name, size)
                for i in range(size):
                    if name in ALWAYS:
                        lists[k].append((name, i, now[i]))
                    elif k == 0:
                        if name not in SHARED or was[i] != now[i]:
                            put(name, now[i], off=i)
                    elif was[i] != now[i]:
                        lists[k].append((name, i, now[i]))
                        notes["put in mid-picture"] += 1
            last = steps[k][1]
        for k in range(4):
            assert len(lists[k]) <= TIN_MAX, (pi, k, len(lists[k]))
            base = nes.sym["tRivIn"] + k * (1 + 3 * TIN_MAX)
            nes.poke(base, len(lists[k]))
            for j, (name, i, v) in enumerate(lists[k]):
                a = nes.sym[name] + i
                nes.poke(base + 1 + 3 * j, a & 255, a >> 8, v)
        nes.poke("tKeys", e1.get("hKeys"))
        nes.poke("tNew", e1.get("hNewKeys"))
        nes.poke("tSteps", n)
        request(nes)
        notes["steps"] += n
        # the Game Boy after its last step
        end = steps[-1][1]
        for name, size in COMPARED:
            got = nes.peek(name, size) if size > 1 else bytes([nes.peek(name)])
            want = end.bytes(name, size)
            for i in range(size):
                if got[i] != want[i]:
                    diffs.append(f"picture {pi} (frame {end.f}, {n} steps): {byte_name(name, i)}: "
                                 f"{got[i]} for {want[i]}")
                    put(name, want[i], off=i)
        # a bump: a rival that was not reeling (or stopped in this picture: its count is taken
        # down first) has STUN_TIME (the cars are moved at the last step)
        bumps = sum(1 for r in range(7)
                    if steps[-1][0].get("wRivals", 1, 16 * r + 4) <= n and end.get("wRivals", 1, 16 * r + 4) == 90)
        notes["bumps"] += bumps
        sfx, dmg = nes.peek("tRivSfx"), nes.peek("tRivDmg")
        if ((sfx - sfx0) & 255, (dmg - dmg0) & 255) != (bumps, bumps):
            diffs.append(f"picture {pi} (frame {end.f}): Sfx {(sfx - sfx0) & 255}, Damage {(dmg - dmg0) & 255} "
                         f"calls for {bumps} bumps")
        sfx0, dmg0 = sfx, dmg
    if not keep:
        os.remove(path)
    # what the run was like, from the Game Boy's last state
    end = pics[-1]["steps"][-1][1]
    laps = [end.get("wRivals", 1, 16 * r + 11) for r in range(7)]
    hops = sum(1 for a, b in zip(pics, pics[1:]) for r in range(7)
               if a["steps"][-1][0].get("wRivals", 1, 16 * r + 13) == 0 and a["steps"][-1][1].get("wRivals", 1, 16 * r + 13) != 0)
    print(f"track {track} {driver:5} level {level}: {len(pics)} pictures, {notes['steps']} steps "
          f"({frames} frames); bumps {notes['bumps']}, flights begun {hops}, laps up/down {laps}, "
          f"lap {end.get('wLap')}; put in mid-picture {notes['put in mid-picture']} bytes, "
          f"pictures skipped {notes['long']}, outside writes {notes['outside']}: "
          f"{len(diffs)} differences")
    for d in diffs[:40]:
        print("   ", d)
    return len(diffs)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    keep = None
    if "--keep" in sys.argv:
        keep = sys.argv[sys.argv.index("--keep") + 1]
        args.remove(keep)
    verbose = "-v" in sys.argv
    if args:
        track, driver, level = int(args[0]), args[1], int(args[2])
        frames = int(args[3]) if len(args) > 3 else 2400
        total = check_run(track, driver, level, frames, keep, verbose)
    else:
        total, runs = 0, 0
        build_test_rom()
        for track in range(5):                  # (a process a run: the emulator's core is
            for di, driver in enumerate(("auto", "weave", "wall")):     # loaded once in one)
                out = subprocess.run([sys.executable, os.path.abspath(__file__), str(track), driver,
                                      str((track + 2 * di + 3) % 5), "2400"] + sys.argv[1:],
                                     capture_output=True, text=True)
                print(out.stdout, end="", flush=True)
                if out.returncode and "differences" not in out.stdout:
                    print(out.stderr[-2000:])
                    total += 1
                else:
                    total += int(out.stdout.splitlines()[0].rsplit(": ", 1)[1].split()[0])
                runs += 1
        print(f"check_rivals: {runs} runs, {total} differences")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
