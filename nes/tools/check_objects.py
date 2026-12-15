#!/usr/bin/env python3
"""Check objects.s and hud.s (UpdateObjects, RaceRules and what they call, InitRace, FindGap)
against the Game Boy's own, step for step and variable for variable.

The Game Boy side: tools/gbtrace.cjs with STEPS=: the original Game Boy's build run in an
emulator, all its RAM written out at four places in every step of the game: (1) into
RaceRules, (2) out of it, (3) into UpdateObjects, (4) out of it.

The NES side: the ROM built with -D OBJTEST (make OUT=build/objtest AFLAGS="-D OBJTEST"; this
script builds it), in the logic test mode (tMode = 2).  In that build RaceRules and
UpdateObjects each begin by reading a tape and end by writing one (TapeIn, TapeOut in
objects.s); nothing else differs.  For every call of either routine:
  * before it, the script puts in everything the routine can read, from the Game Boy's RAM at
    the same place: the two modules' OWN variables and other modules' that they read (INPUTS:
    the car's state, speed, the rivals' records and order, the keys ...).  (Only the bytes
    that differ from what the ROM has go on the tape; the ROM has what its last routine
    left, which was compared.)  So each routine starts from exactly what the Game Boy's did.
  * after it, every OWN variable, and what it writes of other modules' (OUTPUTS: the speed,
    the boost, the shove, the rivals' records, the sounds asked for), must be the Game Boy's
    at the same place.
  * an OWN variable that is not, on the Game Boy, what it was out of the last routine was
    written from outside (Drive, MoveRivals, the wreck's drawing, the test driver's own pokes;
    those modules are stubs here).  Only the variables in SHARED may be (and what the trace's
    POKE= names); any other is reported as a difference.
A race's start is checked first: the variables filled with rubbish, InitRace and FindGap
called, compared with the Game Boy's at its first step.

O_D and O_X (where a thing was last drawn) are put in and compared as the Game Boy's bytes
here (UpdateObjects only clears O_D); what the drawing makes of them, and hGapD, hGapN, are
this screen's numbers: tools/check_objdraw.py.

usage: check_objects.py                  the whole suite (traces made in $OBJTRACES or a
                                         temporary directory; KEEP=1 keeps them)
       check_objects.py NAME ...         those runs of the suite (see SUITE)
       check_objects.py --trace T.trace T.steps.gz     one trace made by hand
"""
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
NES_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ctypes  # noqa: E402
import nesrun  # noqa: E402


class Nes(nesrun.Nes):
    """nesrun's, with every question of the core's answered: an option it is not given was
    left as the core's own struct had it (whatever was on the stack), and now and then the
    core died of it as it loaded."""

    def _env(self, cmd, data):
        ok = super()._env(cmd, data)
        if cmd == 15 and not ok:                    # GET_VARIABLE: no value
            ctypes.cast(data, ctypes.POINTER(nesrun.Variable))[0].value = None
        elif cmd == 31:                             # GET_SAVE_DIRECTORY
            ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = ctypes.cast(self.sysdir, ctypes.c_char_p)
            return True
        return ok

PY = sys.executable
BATCH = min(int(os.environ.get("BATCH", "6")), 8)   # steps of the game in one go (the tapes are 2048 bytes)
SREC = 5 + 128 + 8192

# name: bytes.  The two modules' own variables.
OWN = {"wObjs": 16, "wHealth": 1, "wDirt": 1, "wAir": 1, "wFloat": 1, "wGapChunk": 1, "wGaps": 2,
       "wZ": 2, "wVZ": 2, "wLanded": 1, "wBarrierHit": 1,
       "wState": 1, "wCount": 1, "wLap": 1, "wPlace": 1, "wLastChunk": 1, "wLapDebt": 1,
       "wLaps": 1, "wBoosts": 1, "wBoom": 1, "wDepart": 1, "wGone": 3, "wGoneV": 2, "wTextT": 1}
# ... of them, those declared in other files than objects.s's objVars and hud.s's hudVars:
# TapeOut writes them after those two, in this order (objects.s TapeExtra)
TAPE_EXTRA, TAPE_EXTRA_LEN = {}, 0
for _n, _s in (("wHealth", 1), ("wDirt", 1), ("wAir", 1), ("wGapChunk", 1), ("wZ", 2), ("wLanded", 1),
               ("wState", 1), ("wBoosts", 1), ("wBoom", 1), ("wDepart", 1), ("wGone", 3)):
    TAPE_EXTRA[_n] = TAPE_EXTRA_LEN
    TAPE_EXTRA_LEN += _s
# ... of them, those other modules write too (so a change between two of our routines is
# theirs): Damage's callers and the test driver's top-up (wHealth), RailTest (wLanded), Drive
# firing a boost (wBoosts), the wreck's drawing (wBoom).
SHARED = {"wHealth", "wLanded", "wBoosts", "wBoom"}
# Other modules' variables the routines read: put in before each routine.
INPUTS = {"wS": 3, "wA": 2, "wTheta": 3, "wSpeed": 2, "wDs": 2, "wBoost": 1, "wArmour": 1,
          "wRivals": 112, "wOrder": 7, "wShove": 2, "hDriven": 1, "hKeys": 1, "hNewKeys": 1,
          "wResTile": 1, "wLevel": 1, "wMode": 1, "wThings": 64}
# ... and those they write: compared after each routine.
OUTPUTS = {"wSpeed": 2, "wBoost": 1, "wShove": 2, "wRivals": 112}
OBJ_MASK = bytes([255, 255, 255, 255, 0, 0, 255, 0] * 2)       # (not O_D, O_X, O_XH)
SFX_PRI = [1, 2, 2, 4, 1, 3, 3]
SFX_NAME = {0: "skid", 2: "hit", 4: "boost", 6: "boom", 8: "alarm", 10: "crunch", 12: "rock"}

# name: (frames, script, environment)
SUITE = {
    # every thing on the road driven over, on every track (3 and 4 have gaps, 1 ice)
    "hit0": (3000, "hitter:0-3000", {"TRACK": 0}),
    "hit1": (3000, "hitter:0-3000", {"TRACK": 1}),
    "hit2": (3000, "hitter:0-3000", {"TRACK": 2}),
    "hit3": (3000, "hitter:0-3000", {"TRACK": 3}),
    "hit4": (3000, "hitter:0-3000", {"TRACK": 4}),
    # ... the nose held up and down in the air, the other cars (their armour)
    "noseD2": (2400, "hitter:0-2400", {"TRACK": 2, "NOSE": "D", "CAR": 1}),
    "noseU3": (2400, "hitter:0-2400", {"TRACK": 3, "NOSE": "U", "CAR": 2}),
    "noseU4": (2400, "hitter:0-2400", {"TRACK": 4, "NOSE": "U", "CAR": 3}),
    "noseD0": (2400, "hitter:0-2400", {"TRACK": 0, "NOSE": "D", "CAR": 3, "MORTAL": 1}),
    # rough drivers: leaning on the rails, random stabs, weaving (dirt, pads, bumps, pounces)
    "wall0": (2400, "wall:0-2400", {"TRACK": 0}),
    "rand1": (2400, "rand:0-2400", {"TRACK": 1}),
    "weave2": (2400, "weave:0-2400", {"TRACK": 2}),
    "rand3": (2400, "rand:0-2400", {"TRACK": 3}),
    "weave4": (2400, "weave:0-2400", {"TRACK": 4}),
    "dodge3": (2400, "dodger:0-2400", {"TRACK": 3, "MORTAL": 1}),
    # the gap, mortal (the README's recipe): across it in the air ...
    "gap3": (520, "auto:0-520", {"TRACK": 3, "MORTAL": 1, "POKE": "wS+2=48@250"}),
    # ... too slow off its pad: coming down in it
    "gapslow3": (700, "auto:0-330,brake:288-318", {"TRACK": 3, "MORTAL": 1, "POKE": "wS+2=49@250"}),
    # ... the pad missed: on the ground in it
    "gapmiss3": (600, "left:0-600", {"TRACK": 3, "MORTAL": 1, "POKE": "wS+2=49@250"}),
    "gapnoseU3": (600, "auto:0-600", {"TRACK": 3, "MORTAL": 1, "POKE": "wS+2=49@250", "NOSE": "U", "CAR": 2}),
    # RING ROAD's two gaps, mortal
    "gap4": (1500, "auto:0-1500", {"TRACK": 4, "MORTAL": 1, "POKE": "wS+2=33@250"}),
    "gap4b": (900, "auto:0-900", {"TRACK": 4, "MORTAL": 1, "POKE": "wS+2=55@250"}),
    "gapmiss4": (700, "right:0-700", {"TRACK": 4, "MORTAL": 1, "POKE": "wS+2=56@250"}),
    # whole races to the flag and well past it: three laps, five (HARD)
    "race0": (9000, "racer:0-9000", {"TRACK": 0}),
    "race2": (9000, "racer:0-9000", {"TRACK": 2, "LEVEL": 2, "CAR": 1}),
    "race3": (9000, "hitter:0-9000,boost:0-9000", {"TRACK": 3, "LEVEL": 1}),
    "race5laps1": (13500, "racer:0-13500", {"TRACK": 1, "LEVEL": 4, "CAR": 3}),
    # ... the last lap from early on, every track (the finish, the car off up the road)
    "flag0": (2600, "auto:0-2600", {"TRACK": 0, "POKE": "wLap=3@600,wS+2=40@650"}),
    "flag1": (2600, "hitter:0-2600", {"TRACK": 1, "POKE": "wLap=3@600,wS+2=40@650"}),
    "flag2": (2600, "weave:0-2600", {"TRACK": 2, "POKE": "wLap=3@600,wS+2=40@650"}),
    "flag3": (2600, "auto:0-2600", {"TRACK": 3, "POKE": "wLap=3@600,wS+2=40@650"}),
    "flag4": (2600, "auto:0-2600", {"TRACK": 4, "POKE": "wLap=3@600,wS+2=40@650"}),
    # ranked out: last over the line (EXPERT's field, leaning on a rail), and at the second lap
    "ranked": (5200, "wall:0-5200", {"TRACK": 0, "LEVEL": 5}),
    "ranked2": (6500, "weave:0-6500", {"TRACK": 0, "LEVEL": 5, "CAR": 3}),
    # out of energy: the wreck; and low on it: the alarm
    "boom0": (3000, "wall:0-3000", {"TRACK": 0, "MORTAL": 1}),
    "boom2": (3000, "hitter:0-3000", {"TRACK": 2, "MORTAL": 1, "CAR": 2}),
    # back across the line and over it again (the lap's debt), by the driver's poke
    "debt": (1600, "auto:0-1600", {"TRACK": 0, "POKE": "wS+2=62@400,wS+2=63@520,wS+2=2@523,wS+2=63@700"}),
    # PRACTICE (no damage, never ranked out), no rivals
    "practice": (4200, "wall:0-4200", {"TRACK": 0, "MODE": 1, "MORTAL": 1}),
    "norivals": (3000, "hitter:0-3000", {"TRACK": 3, "LEVEL": 0, "MORTAL": 1}),
    "practice3": (2400, "hitter:0-2400", {"TRACK": 3, "MODE": 1, "MORTAL": 1}),
    # a jump pad taken too slowly to leave the ground; the pit's recharge patches, low on energy
    "slowpad0": (700, "auto:0-700", {"TRACK": 0, "POKE": "wS+2=15@300,wS+1=20@300,wSpeed=0@300,wSpeed+1=1@300"}),
    "heal0": (900, "left:0-900", {"TRACK": 0, "MORTAL": 1, "POKE": "wHealth=10@200"}),
    # sitting on the grid, then braking to a stop on a recharge patch
    "idle": (900, "B:300-420,A:421-900", {"TRACK": 0, "MORTAL": 1}),
}


def gb_symbols(rom):
    sym = {}
    for line in open(os.path.splitext(rom)[0] + ".sym"):
        m = re.match(r"^([0-9a-f]+):([0-9a-f]+) (\S+)", line, re.I)
        if m:
            sym[m.group(3)] = int(m.group(2), 16)
    return sym


class Snap:
    """The Game Boy's RAM at one of the four places."""

    def __init__(self, rec, sym):
        self.tag = rec[0]
        self.frame = int.from_bytes(rec[1:5], "little", signed=True)
        self.rec, self.sym = rec, sym

    def get(self, name, n=1, off=0):
        a = self.sym[name] + off
        base = 5 + a - 0xFF80 if a >= 0xFF80 else 133 + a - 0xC000
        return bytes(self.rec[base:base + n])

    def val(self, name, n=1, off=0):
        return int.from_bytes(self.get(name, n, off), "little")


def read_steps(path, sym):
    """The trace's steps: for each, its four places."""
    with gzip.open(path, "rb") as f:
        while True:
            four = [f.read(SREC) for _ in range(4)]
            if len(four[3]) < SREC:
                return
            snaps = [Snap(r, sym) for r in four]
            assert [s.tag for s in snaps] == [1, 2, 3, 4], [s.tag for s in snaps]
            yield snaps


def make_trace(name, outdir):
    frames, script, env = SUITE[name]
    trace = os.path.join(outdir, name + ".trace")
    steps = os.path.join(outdir, name + ".steps.gz")
    if not (os.path.exists(trace) and os.path.exists(steps)):
        e = dict(os.environ, STEPS=steps, **{k: str(v) for k, v in env.items()})
        subprocess.run(["node", os.path.join(HERE, "gbtrace.cjs"), str(frames), script, trace],
                       check=True, env=e, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return trace, steps


def build_test_rom():
    subprocess.run(["make", "-C", NES_DIR, f"PY={PY}", "OUT=build/objtest", "AFLAGS=-D OBJTEST"],
                   check=True, stdout=subprocess.DEVNULL)
    return os.path.join(NES_DIR, "build", "objtest", "fsub.nes")


class Rig:
    """The OBJTEST ROM, stepped against a trace's steps by its tape (TapeIn in objects.s)."""

    VOLATILE = ("wS", "wA", "hDriven", "hKeys", "hNewKeys")     # (the ROM's own frame changes
                                                                # these; in this build's logic mode
                                                                # Drive, MoveRivals and DriveSound
                                                                # are left out: the tape is theirs)

    def __init__(self, rom, keep_drawn=False):
        self.nes = nes = Nes(rom)
        self.sym = sym = nes.labels(os.path.splitext(rom)[0] + ".lbl")
        nes.start(wColour=0, tMode=2)   # (the main loop runs in a race: through the menu)
        self.keep_drawn = keep_drawn    # O_D, O_X stay the ROM's own (check_objdraw.py)
        self.objlen = sym["objVarsEnd"] - sym["objVars"]
        self.hudlen = sym["hudVarsEnd"] - sym["hudVars"]
        self.short = self.objlen + self.hudlen + TAPE_EXTRA_LEN + 10
        self.long = self.short + 112
        self.reset()

    def reset(self):
        """For another trace (the emulator's core can be loaded once in a process)."""
        self.mirror = {}                # address: the byte the ROM has there, as far as known
        self.diffs = Counter()          # (variable, where)
        self.first = []                 # the first few, in full
        self.outside = Counter()        # writes from outside, by variable
        self.compared = 0
        self.sounds = Counter()
        self.allowed = set()            # (the trace's own pokes)
        self.last = None                # the Game Boy's own variables out of the last routine
        self.started = False

    def differ(self, name, where, snap, got, want):
        self.diffs[(name, where)] += 1
        if len(self.first) < 12:
            self.first.append(f"frame {snap.frame} {where}: {name} is {got.hex()}, the Game Boy's {want.hex()}")

    def drawn(self, name, i):
        """A byte the drawing writes (check_objdraw.py, which draws, keeps the ROM's own): a
        thing's O_D, O_X, O_XH; a rival's R_D, R_X, R_TURN (PlaceRivals)."""
        return self.keep_drawn and ((name == "wObjs" and i % 8 in (4, 5, 7)) or
                                    (name == "wRivals" and i % 16 in (9, 10, 14)))

    def pokes(self, snap, first_hook):
        """The tape's blocks for one routine: what differs from the Game Boy's RAM there."""
        out = []
        for names in (OWN, INPUTS):
            for name, n in names.items():
                base = self.sym[name]
                always = first_hook and name in self.VOLATILE
                for i, b in enumerate(snap.get(name, n)):
                    if self.drawn(name, i):
                        continue
                    if always or self.mirror.get(base + i) != b:
                        out.append((base + i, b))
                        self.mirror[base + i] = b
        return out

    def expect(self, snap):
        """After a routine the ROM should have what the Game Boy had."""
        for names in (OWN, OUTPUTS):
            for name, n in names.items():
                base = self.sym[name]
                for i, b in enumerate(snap.get(name, n)):
                    if not self.drawn(name, i):
                        self.mirror[base + i] = b

    def note_outside(self, snap, where):
        """The Game Boy's own variables against what they were out of the last routine."""
        now = {name: snap.get(name, n) for name, n in OWN.items()}
        if self.last is not None:
            for name in OWN:
                a, b = self.last[name], now[name]
                if name == "wObjs":
                    a, b = (bytes(x & m for x, m in zip(v, OBJ_MASK)) for v in (a, b))
                if a != b:
                    if name in SHARED or name in self.allowed:
                        self.outside[name] += 1
                    else:
                        self.differ(name + " (written from outside on the Game Boy)", where, snap, a, b)
        self.last = None

    @staticmethod
    def tape(pokes):
        out = bytearray()
        for i in range(0, len(pokes), 84):
            part = pokes[i:i + 84]
            out.append(len(part))
            for a, b in part:
                out += bytes((a & 255, a >> 8, b))
        out.append(0)
        return out

    def field(self, dump, name, n):
        a = self.sym[name]
        if self.sym["objVars"] <= a < self.sym["objVarsEnd"]:
            off = a - self.sym["objVars"]
        elif self.sym["hudVars"] <= a < self.sym["hudVarsEnd"]:
            off = self.objlen + a - self.sym["hudVars"]
        elif name in TAPE_EXTRA:
            off = self.objlen + self.hudlen + TAPE_EXTRA[name]
        else:
            off = self.objlen + self.hudlen + TAPE_EXTRA_LEN + {"wSpeed": 0, "wBoost": 2, "wShove": 3,
                                                                 "wRivals": 10}[name]
        return bytes(dump[off:off + n])

    def check(self, dump, before, after, where, names):
        ok = True
        for name, n in names.items():
            if name == "wRivals" and len(dump) < self.long:
                continue
            got, want = self.field(dump, name, n), after.get(name, n)
            if name == "wObjs" and self.keep_drawn:
                got, want = (bytes(x & m for x, m in zip(v, OBJ_MASK)) for v in (got, want))
            if name == "wRivals" and self.keep_drawn:
                got, want = (bytes(0 if self.drawn(name, i) else x for i, x in enumerate(v)) for v in (got, want))
            self.compared += 1
            if got != want:
                self.differ(name, where, after, got, want)
                ok = False
        if before is not None:          # the sounds asked for, as the Game Boy's Sfx takes them
            at = self.objlen + self.hudlen + TAPE_EXTRA_LEN + 5
            asked = list(dump[at + 1:at + 1 + min(dump[at], 4)])
            playing, pri = before.val("wSfxPtr", 1, 1), before.val("wSfxPri")
            new, newpri = before.val("wSfxNew"), before.val("wSfxNewPri")
            for a in asked:
                self.sounds[SFX_NAME.get(a, a)] += 1
                c = SFX_PRI[a >> 1]
                if playing and pri != c and pri > c:
                    continue
                if new and newpri != c and newpri > c:
                    continue
                new, newpri = (a >> 1) + 1, c
            self.compared += 1
            want = (after.val("wSfxNew"), after.val("wSfxNewPri"))
            if (new, newpri) != want or dump[at] > 4:
                self.differ("sounds", where, after, bytes((new, newpri)), bytes(want))
                ok = False
        return ok

    def start(self, s1):
        """A race's start: the track's tables and the menu's lines in, this module's variables
        full of rubbish, the ROM told to set a race up before its next step."""
        nes = self.nes
        for name in ("wCurve3", "wPaceTab", "wThings", "wWind", "wScenery"):
            nes.poke(name, *s1.get(name, 64))
        for name in ("wTrack", "wCar", "wLevel", "wMode", "wEngine", "wColour"):
            nes.poke(name, *s1.get(name))
        for name, n in OWN.items():         # (those declared outside the two files' blocks are
            nes.poke(name, *([0 if name in TAPE_EXTRA else 0xA5] * n))     # cleared by StartRace)
        for name in ("wS", "wA", "wTheta"):         # (the Game Boy's RAM is all clear at a race's
            nes.poke(name, 0, 0, 0)                 # start, and FindGap picks a gap by wS)
        nes.poke("tObjInit", 1)
        self.mirror.clear()

    def run(self, steps):
        """Some steps of the game (each its four places) in one go."""
        nes, sym = self.nes, self.sym
        tape = bytearray()
        init = not self.started
        if init:
            self.start(steps[0][0])
            self.started = True
        for s1, s2, s3, s4 in steps:
            self.note_outside(s1, "into RaceRules")
            tape += self.tape(self.pokes(s1, True))
            self.expect(s2)
            self.last = {name: s2.get(name, n) for name, n in OWN.items()}
            self.note_outside(s3, "into UpdateObjects")
            tape += self.tape(self.pokes(s3, False))
            self.expect(s4)
            self.last = {name: s4.get(name, n) for name, n in OWN.items()}
        assert len(tape) <= 2048 and len(steps) * (self.short + self.long) + self.short <= 2048, len(tape)
        nes.poke("tTape", *tape)
        nes.poke("tIn", sym["tTape"] & 255, sym["tTape"] >> 8)
        nes.poke("tOut", sym["tTapeOut"] & 255, sym["tTapeOut"] >> 8)
        done = nes.peek("tDone")
        nes.poke("tSteps", len(steps))
        nes.poke("tReq", 1)
        for _ in range(12):
            nes.run()
            if nes.peek("tDone") != done:
                break
        else:
            raise RuntimeError("the ROM did not finish its steps")
        n = init * self.short + len(steps) * (self.short + self.long)
        got = (nes.peek("tOut") | nes.peek("tOut", off=1) << 8) - sym["tTapeOut"]
        assert got == n, (got, n)
        out = nes.peek("tTapeOut", n)
        at = 0
        ok = True
        if init:
            ok &= self.check(out[:self.short], None, steps[0][0], "after the start", OWN)
            at = self.short
        for s1, s2, s3, s4 in steps:
            d = out[at:at + self.short]
            ok &= self.check(d, s1, s2, "out of RaceRules", {**OWN, **OUTPUTS})
            at += self.short
            d = out[at:at + self.long]
            ok &= self.check(d, s3, s4, "out of UpdateObjects", {**OWN, **OUTPUTS})
            at += self.long
        if not ok:
            self.mirror.clear()         # (all of it in again)


class Seen:
    """What a trace exercised, from the Game Boy's own RAM."""

    def __init__(self):
        self.c = Counter()

    def step(self, snaps):
        s1, s2, s3, s4 = snaps
        c = self.c
        v1 = lambda n, k=1: s1.val(n, k)
        c["steps"] += 1
        c["countdown steps"] += v1("wState") == 1
        c["go"] += v1("wState") == 1 and s2.val("wState") == 0
        c["laps done"] += s2.val("wLap") > v1("wLap")
        c["boost for a lap"] += s2.val("wBoosts") > v1("wBoosts")
        c["place changed"] += s2.val("wPlace") != v1("wPlace")
        c["ranked out"] += v1("wState") == 0 and s2.val("wState") == 3 and v1("wHealth") != 0
        c["out of energy (boom)"] += s2.val("wBoom") == 1 and v1("wBoom") == 0
        c["finished"] += v1("wState") == 0 and s2.val("wState") == 2
        c["car off up the road, steps"] += v1("wDepart") == 1
        c["car gone"] += v1("wDepart") == 1 and s2.val("wDepart") == 2
        c["place's clock, steps"] += s2.val("wTextT") != v1("wTextT")
        c["place's clock full"] += v1("wTextT") == 254 and s2.val("wTextT") == 255
        c["back across the line"] += s2.val("wLapDebt") > v1("wLapDebt")
        c["over it again"] += s2.val("wLapDebt") < v1("wLapDebt")
        a3, a4 = s3.val("wAir"), s4.val("wAir")
        c["steps in the air"] += a3 != 0
        c["jump pad"] += a3 == 0 and a4 == 1 and s4.val("wFloat") == 0
        o = s4.get("wObjs", 8)
        on = (o[0] & 7 == 3 and a3 == 0 and ((o[1] | o[2] << 8) + 24) & 0xFFFF <= 48
              and (s3.val("wA", 1, 1) - o[3] + 18) & 255 <= 36)
        c["on a jump pad, too slow"] += on and a4 == 0
        c["gap's pad"] += a3 == 0 and a4 == 1 and s4.val("wFloat") == 1
        c["bounce"] += a3 == 1 and a4 == 2
        c["landing"] += a3 != 0 and a4 == 0
        c["nose up in the air"] += a3 != 0 and bool(s3.val("hKeys") & 0x80)
        c["nose down in the air"] += a3 != 0 and bool(s3.val("hKeys") & 0x40)
        c["came down in the gap"] += a3 != 0 and a4 == 0 and s4.val("wHealth") == 0 and s3.val("wHealth") != 0
        c["on the ground in the gap"] += a3 == 0 and s4.val("wHealth") == 0 and s3.val("wHealth") != 0
        c["dirt"] += s4.val("wDirt") == 30 and s3.val("wDirt") != 30
        c["dirt's drag"] += s3.val("wDirt") != 0 and s4.val("wSpeed", 2) < s3.val("wSpeed", 2)
        c["recharge steps"] += s4.val("wHealth") > s3.val("wHealth")
        c["recharge, the last point"] += s4.val("wHealth") == 64 and s3.val("wHealth") == 63
        c["damage (a barrier)"] += s4.val("wHealth") < s3.val("wHealth") and s4.val("wBarrierHit") != s3.val("wBarrierHit")
        c["no damage in PRACTICE"] += s4.val("wHealth") == s3.val("wHealth") and s4.val("wBarrierHit") != s3.val("wBarrierHit") and s3.val("wMode") == 1
        c["boost pad"] += s4.val("wBoost") == 45 and s3.val("wBoost") == 0
        c["barrier"] += s4.val("wBarrierHit") != s3.val("wBarrierHit")
        c["pounce"] += s4.get("wRivals", 112) != s3.get("wRivals", 112)
        c["second gap picked"] += s4.val("wGapChunk") != s3.val("wGapChunk")
        for i in (0, 8):
            k = s4.val("wObjs", 1, i)
            if k and (k != s3.val("wObjs", 1, i) or s4.val("wObjs", 1, i + 6) != s3.val("wObjs", 1, i + 6)):
                c[f"thing kind {k & 7} seen"] += 1


def run_trace(rig, trace, steps, name=""):
    info = json.loads(open(trace, "rb").readline())
    sym = gb_symbols(info["rom"])
    rig.reset()
    for pk in info.get("poke", "").split(","):
        m = re.match(r"^(\w+)", pk)
        if m:
            rig.allowed.add(m.group(1))
    seen = Seen()
    n = 0
    batch = []
    for snaps in read_steps(steps, sym):
        seen.step(snaps)
        if n == 0:
            rig.run([snaps])            # (with the race's start)
        else:
            batch.append(snaps)
            if len(batch) == BATCH:
                rig.run(batch)
                batch = []
        n += 1
    if batch:
        rig.run(batch)
    bad = sum(rig.diffs.values())
    out = ", ".join(f"{k}: {v}" for k, v in sorted(rig.outside.items())) or "none"
    print(f"{name or os.path.basename(trace)}: track {info['menu']['TRACK']}, {info['script']}"
          f"{' ' + info['poke'] if info.get('poke') else ''}{' mortal' if info['mortal'] else ''}: "
          f"{n} steps, {rig.compared} comparisons, {bad} differ; written from outside: {out}")
    for line in rig.first:
        print("   ", line)
    for (var, where), k in sorted(rig.diffs.items()):
        print(f"    {var} {where}: {k}")
    return bad, n, rig.compared, seen.c, rig.sounds, rig.outside


def safely(main):
    """Run main in a process of its own, again if the emulator's core dies as it loads (it
    does now and then when several are started at once on this machine)."""
    if os.environ.get("OBJ_CHILD"):
        return main()
    for _ in range(5):
        code = subprocess.run([sys.executable] + sys.argv, env=dict(os.environ, OBJ_CHILD="1")).returncode
        if code != -6:
            return code
    return code


def main():
    args = sys.argv[1:]
    rig = Rig(build_test_rom())
    if args and args[0] == "--trace":
        bad, *_ = run_trace(rig, args[1], args[2])
        return 1 if bad else 0
    names = args or list(SUITE)
    keep = os.environ.get("OBJTRACES")
    tmp = None
    if not keep:
        tmp = tempfile.TemporaryDirectory()
        keep = tmp.name
    os.makedirs(keep, exist_ok=True)
    total_bad = total_n = total_cmp = 0
    seen, sounds, outside = Counter(), Counter(), Counter()
    for name in names:
        trace, steps = make_trace(name, keep)
        bad, n, cmp_, c, s, o = run_trace(rig, trace, steps, name)
        total_bad += bad
        total_n += n
        total_cmp += cmp_
        seen.update(c)
        sounds.update(s)
        outside.update(o)
        if tmp and not os.environ.get("KEEP"):
            os.remove(trace)
            os.remove(steps)
    print(f"\ncheck_objects: {len(names)} runs, {total_n} steps, {total_cmp} comparisons, {total_bad} differ")
    print("what the runs exercised (the Game Boy's own count):")
    for k, v in seen.items():
        print(f"    {k}: {v}")
    print("    sounds asked for: " + ", ".join(f"{k} {v}" for k, v in sorted(sounds.items(), key=str)))
    print("    written from outside: " + ", ".join(f"{k} {v}" for k, v in sorted(outside.items())))
    return 1 if total_bad else 0


if __name__ == "__main__":
    sys.exit(safely(main))
