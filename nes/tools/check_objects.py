#!/usr/bin/env python3
"""Check objects.s and hud.s (UpdateObjects, RaceRules and what they call, InitRace, FindGap)
against the Game Boy's own, step for step and variable for variable.

The Game Boy side: tools/gbtrace.cjs with STEPS=: the original Game Boy's build run in an
emulator, all its RAM written out at four places in every step of the game: (1) into
RaceRules, (2) out of it, (3) into UpdateObjects, (4) out of it.

The NES side: the ROM built with -D OBJTEST (make OUT=build/objtest AFLAGS="-D OBJTEST"; this
script builds it), in the logic test mode (tMode = 2), a step at a time.  That build stops at
the top of RaceRules and of UpdateObjects for this script (TestWait in objects.s), nothing
else differs.  At each stop:
  * every variable the two modules OWN is compared with the Game Boy's at the same place.
    Out of a routine (2, 4): it must be the same.  Into one (1, 3): if it is not, somebody
    else's code wrote it in between on the Game Boy (Drive, MoveRivals, the wreck's drawing,
    the test driver's own pokes; those modules are stubs here): it is counted as a "write
    from outside" and the Game Boy's value put in.  Only the variables in SHARED may be
    written from outside (and what the trace's POKE= names); any other is a difference.
  * every variable the routines READ that another module owns (INPUTS: the car's state,
    speed, the rivals' records and order, the keys ...) is put in from the Game Boy's RAM
    at that same place, so the routine starts from exactly what the Game Boy's did.
  * out of a routine, what it WRITES of other modules' (OUTPUTS: the speed, the boost, the
    shove, the rivals' records, the sounds asked for) is compared as well.
A race's start is checked first: the variables filled with rubbish, InitRace and FindGap
called, compared with the Game Boy's at its first step.

Left out of the comparison: O_D and O_X (bytes 4, 5, 7 of a thing's record: where it was
last drawn, this screen's numbers; tools/check_objdraw.py), hGapD, hGapN (the same).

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
from nesrun import Nes  # noqa: E402

PY = sys.executable
SREC = 5 + 128 + 8192

# name: bytes.  The two modules' own variables.
OWN = {"wObjs": 16, "wHealth": 1, "wDirt": 1, "wAir": 1, "wFloat": 1, "wGapChunk": 1, "wGaps": 2,
       "wZ": 2, "wVZ": 2, "wLanded": 1, "wBarrierHit": 1,
       "wState": 1, "wCount": 1, "wLap": 1, "wPlace": 1, "wLastChunk": 1, "wLapDebt": 1,
       "wLaps": 1, "wBoosts": 1, "wBoom": 1, "wDepart": 1, "wGone": 3, "wGoneV": 2, "wTextT": 1}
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
    "flag0": (2600, "auto:0-2600", {"TRACK": 0, "POKE": "wLap=3@600,wS+2=60@650"}),
    "flag1": (2600, "hitter:0-2600", {"TRACK": 1, "POKE": "wLap=3@600,wS+2=60@650"}),
    "flag2": (2600, "weave:0-2600", {"TRACK": 2, "POKE": "wLap=3@600,wS+2=60@650"}),
    "flag3": (2600, "auto:0-2600", {"TRACK": 3, "POKE": "wLap=3@600,wS+2=60@650"}),
    "flag4": (2600, "auto:0-2600", {"TRACK": 4, "POKE": "wLap=3@600,wS+2=60@650"}),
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
    """The OBJTEST ROM, stepped against a trace's steps."""

    def __init__(self, rom):
        self.nes = nes = Nes(rom)
        nes.labels(os.path.splitext(rom)[0] + ".lbl")
        nes.run(10)
        nes.poke("tMode", 2)
        quiet = 0                       # (the game began before that: let its steps go by)
        while quiet < 4:
            nes.run()
            quiet += 1
            if nes.peek("tObjAt"):
                nes.poke("tObjAt", 0)
                quiet = 0
        self.diffs = Counter()          # (variable, where)
        self.first = []                 # the first few, in full
        self.outside = Counter()        # writes from outside, by variable
        self.compared = 0
        self.sounds = Counter()
        self.allowed = set()            # (the trace's own pokes)

    # --- the ROM's side
    def wait(self, what, want, frames=6):
        for _ in range(frames):
            self.nes.run()
            if self.nes.peek(what) == want:
                return
        raise RuntimeError(f"the ROM did not reach {what} = {want}")

    def put(self, snap, names):
        for name, n in names.items():
            self.nes.poke(name, *snap.get(name, n))

    def differ(self, name, where, snap, got, want):
        self.diffs[(name, where)] += 1
        if len(self.first) < 12:
            self.first.append(f"frame {snap.frame} {where}: {name} is {got.hex()}, the Game Boy's {want.hex()}")

    def compare(self, snap, where, names, strict=True):
        for name, n in names.items():
            got = self.nes.peek(name, n)
            got = bytes([got]) if n == 1 else got
            want = snap.get(name, n)
            if name == "wObjs":
                got = bytes(a & m for a, m in zip(got, OBJ_MASK))
                want = bytes(a & m for a, m in zip(want, OBJ_MASK))
            self.compared += 1
            if got == want:
                continue
            if strict or (name not in SHARED and name not in self.allowed):
                self.differ(name, where, snap, got, want)
            else:
                self.outside[name] += 1
            if name == "wObjs":         # (what was last drawn is the ROM's own)
                cur = self.nes.peek(name, n)
                want = bytes(w if m else c for w, c, m in zip(snap.get(name, n), cur, OBJ_MASK))
            self.nes.poke(name, *want)

    def sfx_check(self, before, after, where):
        n = self.nes.peek("tSfxN")
        asked = list(self.nes.peek("tSfxLog", 8)[:n])
        self.nes.poke("tSfxN", 0)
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
        if (new, newpri) != want:
            self.differ("sounds", where, after, bytes((new, newpri)), bytes(want))

    def start(self, s1):
        """A race's start, compared with the Game Boy's at its first step."""
        nes = self.nes
        for name in ("wCurve3", "wPaceTab", "wThings", "wWind", "wScenery"):
            nes.poke(name, *s1.get(name, 64))
        for name in ("wTrack", "wCar", "wLevel", "wMode", "wEngine", "wColour"):
            nes.poke(name, *s1.get(name))
        for name, n in OWN.items():
            nes.poke(name, *([0xA5] * n))
        nes.poke("tObjInit", 1)
        self.request(s1)
        nes.poke("tObjAt", 0)
        self.wait("tObjInit", 0)
        self.wait("tObjAt", 1)
        self.compare(s1, "after the start", OWN)

    def request(self, s1):
        nes = self.nes
        self.done = nes.peek("tDone")
        nes.poke("tKeys", s1.val("hKeys"))
        nes.poke("tNew", s1.val("hNewKeys"))
        nes.poke("tSteps", 1)
        nes.poke("tReq", 1)
        self.wait("tObjAt", 1)

    def step(self, snaps, first=False):
        """One step of the game: the four places."""
        s1, s2, s3, s4 = snaps
        nes = self.nes
        if first:
            self.start(s1)
        else:
            self.request(s1)
        self.compare(s1, "into RaceRules", OWN, strict=False)
        self.put(s1, INPUTS)
        nes.poke("tSfxN", 0)
        nes.poke("tObjAt", 0)
        self.wait("tObjAt", 2)
        self.compare(s2, "out of RaceRules", OWN)
        self.compare(s2, "out of RaceRules", OUTPUTS)
        self.sfx_check(s1, s2, "out of RaceRules")
        self.compare(s3, "into UpdateObjects", OWN, strict=False)
        self.put(s3, INPUTS)
        nes.poke("tObjAt", 0)
        for _ in range(6):
            nes.run()
            if nes.peek("tDone") != self.done:
                break
        else:
            raise RuntimeError("the ROM did not finish its step")
        self.compare(s4, "out of UpdateObjects", OWN)
        self.compare(s4, "out of UpdateObjects", OUTPUTS)
        self.sfx_check(s3, s4, "out of UpdateObjects")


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
        c["jump pad too slow"] += 0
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
        c["boost pad"] += s4.val("wBoost") == 45 and s3.val("wBoost") == 0
        c["barrier"] += s4.val("wBarrierHit") != s3.val("wBarrierHit")
        c["pounce"] += s4.get("wRivals", 112) != s3.get("wRivals", 112)
        c["second gap picked"] += s4.val("wGapChunk") != s3.val("wGapChunk")
        for i in (0, 8):
            k = s4.val("wObjs", 1, i)
            if k and (k != s3.val("wObjs", 1, i) or s4.val("wObjs", 1, i + 6) != s3.val("wObjs", 1, i + 6)):
                c[f"thing kind {k & 7} seen"] += 1


def run_trace(rom, trace, steps, name=""):
    info = json.loads(open(trace, "rb").readline())
    sym = gb_symbols(info["rom"])
    rig = Rig(rom)
    for pk in info.get("poke", "").split(","):
        m = re.match(r"^(\w+)", pk)
        if m:
            rig.allowed.add(m.group(1))
    seen = Seen()
    n = 0
    for snaps in read_steps(steps, sym):
        rig.step(snaps, first=n == 0)
        seen.step(snaps)
        n += 1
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


def main():
    args = sys.argv[1:]
    rom = build_test_rom()
    if args and args[0] == "--trace":
        bad, *_ = run_trace(rom, args[1], args[2])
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
        bad, n, cmp_, c, s, o = run_trace(rom, trace, steps, name)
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
    sys.exit(main())
