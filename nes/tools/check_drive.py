#!/usr/bin/env python3
"""The car's port (src/drive.s) against the Game Boy's, step for step.

For each race asked for, the Game Boy's build is run with a scripted driver (tools/gbsteps.cjs:
gbtrace.cjs's drivers and menu lines, all its RAM written out just before every call of Drive
and just after it).  The ROM here is put in its logic test mode (tMode = 2) and, for every one
of those steps:
  * what Drive reads that another module owns is put in from the Game Boy's memory before the
    step (wState, wBoosts, wHealth, wDirt, wIce, wAir, wLanded, wBoom, hDriven; wMode, wCar
    from the menu), and the keys its Drive saw (hKeys, hNewKeys);
  * the car's own variables are left as the last step here left them, unless the Game Boy's
    other modules changed them between its two Drives (a rival's knock, a barrier, the grid:
    seen in its own trace as "after the last Drive" differing from "before this one"): then
    its value is put in, and the change counted under "between the steps";
  * one step is made (Drive; the other modules are empty here);
  * every variable Drive owns is compared with the Game Boy's after its Drive, by name; and
    what it does to other modules' (wBoosts, wLanded, wHealth; the calls of Damage and Sfx,
    which the stubs in drive.s note: their effect on wHealth, wSfxNew and wSfxNewPri is worked
    out here as objects.asm and sound.asm have it and compared too).
The car as a race starts (InitCar, LoadCar) is compared with the Game Boy's before its first
Drive, and the tables (build/drive_tabs.inc) and the track's bends and wind with its ROM's.

usage: check_drive.py [--rom ROM] [--frames N] [--drivers auto,weave,wall,rand]
                      [--tracks 0,1,2,3,4] [--cars 0,1,2,3] [--script S] [-j JOBS] [-v]
       check_drive.py --cover ...   the same with a copy of the ROM whose drive.s is marked at
                      every label and after every conditional branch: which were never gone
                      through by these races is listed (so a race can be made that does)
       check_drive.py --cost NODRIVE.nes ...   what a step of Drive costs: the main loop's idle
                      turns after each step, against a ROM built with Drive empty
                      (make OUT=dir AFLAGS=-DNODRIVE)
   env: LEVEL MODE MORTAL POKE GBDIR BINJGB as gbtrace.cjs; KEEP=dir keeps the traces there
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HALF = 128 + 8192
REC = 4 + 2 * HALF

# the variables Drive owns: name, bytes
OWN = [("wS", 3), ("wA", 2), ("wTheta", 3), ("wSpeed", 2), ("wTurn", 2), ("wSky", 2), ("wU", 2), ("wDs", 2),
       ("wThetaIdx", 1), ("wThetaOld", 2), ("wBend", 2), ("wCurve", 1), ("wTurnTab", 64), ("wAccelTab", 64),
       ("wStage", 2), ("wStageAcc", 2), ("wMom", 2), ("wFwd", 2), ("wDKeys", 1), ("wNoControl", 1),
       ("wWall", 1), ("wWallTick", 1), ("wRailEase", 1), ("wCharge", 1), ("wBoost", 1), ("wSlipIdx", 1),
       ("wSlipU", 1), ("wTop", 1), ("wGrip", 2), ("wArmour", 1), ("hU8", 1), ("hRailA", 1), ("hRailD", 1),
       ("hRailC", 1), ("hRailAC", 2)]
# other modules' that Drive reads: put in before every step
PUT = ["wState", "wBoosts", "wHealth", "wDirt", "wIce", "wAir", "wLanded", "wBoom", "hDriven"]
# ... and of those, the ones it writes: compared after (wHealth through Damage's sum)
THEIRS_OUT = ["wBoosts", "wLanded"]
SFX_PRIORITY = [1, 2, 2, 4, 1, 3, 3]            # sound.asm
# the tables: here, and the Game Boy's label
TABLES = [("RSinTab", "RSinTab", 256), ("SecTab", "SecTab", 256), ("TanTab", "TanTab", 256),
          ("DrvCos", "CosTab", 256), ("DrvSinA", "SinATab", 256), ("AccelTab", "AccelTab", 64),
          ("BrakeTab", "BrakeTab", 64), ("TurnFTab", "TurnFTab", 64)]


class Steps:
    """A trace by step (gbsteps.cjs)."""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.info = json.loads(f.readline())
            self.data = f.read()
        self.n = len(self.data) // REC
        self.sym, self.bank = {}, {}
        for line in open(os.path.join(os.path.dirname(self.info["rom"]), "fsub2.sym")):
            m = re.match(r"^([0-9a-f]+):([0-9a-f]+) (\S+)", line, re.I)
            if m:
                self.sym[m.group(3)] = int(m.group(2), 16)
                self.bank[m.group(3)] = int(m.group(1), 16)

    def frame(self, i):
        return self.data[i * REC] | self.data[i * REC + 1] << 8

    def bytes(self, i, when, name, n=1):
        """when: 0 before the step's Drive, 1 after it."""
        a = self.sym[name]
        base = i * REC + 4 + when * HALF + (a - 0xFF80 if a >= 0xFF80 else 128 + a - 0xC000)
        return self.data[base:base + n]

    def get(self, i, when, name, n=1):
        return int.from_bytes(self.bytes(i, when, name, n), "little")

    def rom(self, name, n):
        with open(self.info["rom"], "rb") as f:
            a = self.sym[name]
            f.seek(self.bank[name] * 0x4000 + (a - 0x4000 if a >= 0x4000 else a))
            return f.read(n)


def sfx_model(tr, i, asked):
    """wSfxNew, wSfxNewPri after the calls of Sfx (sound.asm), from the Game Boy's before."""
    playing = tr.get(i, 0, "wSfxPtr", 2) >> 8
    pri = tr.get(i, 0, "wSfxPri")
    new, newpri = tr.get(i, 0, "wSfxNew"), tr.get(i, 0, "wSfxNewPri")
    for a in asked:
        e = a >> 1
        c = SFX_PRIORITY[e]
        if playing and pri != c and pri > c:
            continue
        if new and newpri != c and newpri > c:
            continue
        newpri, new = c, e + 1
    return new, newpri


def one(rom, steps_path, verbose=False, cost=False, cover=0):
    from nesrun import Nes
    tr = Steps(steps_path)
    menu = tr.info["menu"]
    nes = Nes(rom)
    sym = nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
    out = {"steps": tr.n, "diffs": 0, "by_name": {}, "between": {}, "first": [], "setup": [], "idle": []}

    ncov = cover
    hit = bytearray(ncov)
    turn = [0]

    def request():
        done = nes.peek("tDone")
        if ncov:                                        # (a store of any value: two patterns in turn,
            turn[0] ^= 1                                # so one that happens to store the pattern shows
            pat = bytes([0xA5 if turn[0] else 0x5A]) * ncov     # the next time)
            a = sym["cov"] - 0x6000
            nes.wram[a:a + ncov] = list(pat)
        nes.poke("tReq", 1)
        for k in range(8):
            nes.run()
            if nes.peek("tDone") != done:
                if ncov:
                    got = bytes(nes.wram[a:a + ncov])
                    for j in range(ncov):
                        if got[j] != pat[j]:
                            hit[j] = 1
                return k
        raise RuntimeError("the ROM did not answer")

    def request_plain():
        done = nes.peek("tDone")
        nes.poke("tReq", 1)
        for k in range(8):
            nes.run()
            if nes.peek("tDone") != done:
                return k
        raise RuntimeError("the ROM did not answer")

    # the track (the drawing test mode loads it), then the logic's mode
    nes.run(10)
    nes.poke("tMode", 1)
    nes.poke("wTrack", menu["TRACK"])
    nes.run(6)
    request_plain()
    nes.run(4)
    nes.poke("tMode", 2)
    nes.run(2)
    # the tables, the track's bends and wind: as the Game Boy's
    game = open(os.path.join(os.path.dirname(os.path.abspath(rom)), "fixed.bin.game"), "rb").read()
    for mine, theirs, n in TABLES:
        if game[sym[mine] - 0x8000:sym[mine] - 0x8000 + n] != tr.rom(theirs, n):
            out["setup"].append(f"table {mine} is not the Game Boy's {theirs}")
    for name in ("wCurve3", "wWind"):
        if nes.peek(name, 64) != tr.bytes(0, 0, name, 64):
            out["setup"].append(f"{name} is not the Game Boy's")
            nes.poke(name, *tr.bytes(0, 0, name, 64))
    # the car as a race starts
    nes.poke("wCar", menu["CAR"])
    nes.poke("wMode", menu["MODE"])
    nes.poke("tSteps", 0)
    request()
    first_drive = tr.get(0, 0, "hDriven") == 0 and tr.get(0, 0, "wS", 3) == 0
    for name, n in OWN:
        got, want = nes.peek(name, n) if n > 1 else bytes([nes.peek(name)]), tr.bytes(0, 0, name, n)
        if got != want:
            if first_drive or name in ("wTop", "wGrip", "wArmour", "wTurnTab", "wAccelTab"):
                out["setup"].append(f"InitCar: {name} {got.hex()} want {want.hex()}")
            nes.poke(name, *want)
    if not first_drive:
        out["setup"].append("the trace does not begin at the race's first step: only LoadCar's numbers compared")

    for i in range(tr.n):
        # what the Game Boy's other modules did to the car since its last Drive
        if i:
            for name, n in OWN:
                want = tr.bytes(i, 0, name, n)
                if want != tr.bytes(i - 1, 1, name, n):
                    out["between"][name] = out["between"].get(name, 0) + 1
                    nes.poke(name, *want)
        for name in PUT:
            nes.poke(name, tr.get(i, 0, name))
        nes.poke("tSfxN", 0)
        nes.poke("tDamage", 0)
        nes.poke("tKeys", tr.get(i, 1, "hKeys"))
        nes.poke("tNew", tr.get(i, 1, "hNewKeys"))
        nes.poke("tSteps", 1)
        late = request()
        if cost:
            out["idle"].append(-1 if late else nes.peek("idle") | nes.peek("idle", off=1) << 8)
            for name, n in OWN:                         # (Drive is empty there: the Game Boy's car)
                nes.poke(name, *tr.bytes(i, 1, name, n))
            continue
        bad = []
        for name, n in OWN:
            got, want = nes.peek(name, n) if n > 1 else bytes([nes.peek(name)]), tr.bytes(i, 1, name, n)
            if got != want:
                bad.append((name, got.hex(), want.hex()))
                nes.poke(name, *want)
        for name in THEIRS_OUT:
            got, want = nes.peek(name), tr.get(i, 1, name)
            if got != want:
                bad.append((name, f"{got:02x}", f"{want:02x}"))
        # the energy: as Drive left it, less what Damage takes for the cost it was called with
        health, asked = nes.peek("wHealth"), nes.peek("tDamage")
        if asked and menu["MODE"] != 1:
            health = max(0, health - ((tr.get(i, 0, "wArmour") * asked + 3) >> 2))
        if health != tr.get(i, 1, "wHealth"):
            bad.append(("wHealth (Damage %d)" % asked, f"{health:02x}", f"{tr.get(i, 1, 'wHealth'):02x}"))
        n = nes.peek("tSfxN")
        asked = list(nes.peek("tSfxLog", 4)[:n]) if n <= 4 else None
        got = sfx_model(tr, i, asked) if asked is not None else (-1, -1)
        want = (tr.get(i, 1, "wSfxNew"), tr.get(i, 1, "wSfxNewPri"))
        if got != want:
            bad.append((f"wSfxNew, wSfxNewPri (Sfx {asked})", str(got), str(want)))
        out["sfx"] = out.get("sfx", 0) + n
        out["damage"] = out.get("damage", 0) + (1 if nes.peek("tDamage") else 0)
        for name, got, want in bad:
            out["diffs"] += 1
            out["by_name"][name] = out["by_name"].get(name, 0) + 1
            if len(out["first"]) < (40 if verbose else 6):
                out["first"].append(f"step {i} (frame {tr.frame(i)}): {name} {got} want {want}")
    out["hit"] = list(hit)
    out["end"] = (f"s={tr.get(tr.n - 1, 1, 'wS', 3) / 256:.0f} top speed "
                  f"{max(tr.get(k, 1, 'wSpeed', 2) for k in range(tr.n)) / 256:.2f}, "
                  f"{sum(1 for k in range(tr.n) if tr.get(k, 1, 'wWall'))} steps at the rail, "
                  f"{sum(1 for k in range(tr.n) if tr.get(k, 0, 'wAir'))} in the air, "
                  f"{sum(1 for k in range(tr.n) if tr.get(k, 0, 'wIce'))} on ice, "
                  f"{sum(1 for k in range(tr.n) if tr.get(k, 0, 'wDirt'))} on dirt, "
                  f"{out.get('sfx', 0)} Sfx, {out.get('damage', 0)} Damage")
    return out


BRANCHES = {"bcc": "jcc", "bcs": "jcs", "beq": "jeq", "bne": "jne", "bmi": "jmi", "bpl": "jpl",
            "bvc": "jvc", "bvs": "jvs"}


def cover_build(work):
    """A copy of the ROM whose drive.s notes every way through it: a store (which changes
    nothing: no flag, no register) into an array, at each label and after each conditional
    branch, from InitCar on.  -> the ROM's path, [(line number, the line)] for each mark.
    (A branch that always goes is marked "(always)" in the source: nothing after it.)"""
    nes_dir = os.path.join(HERE, "..")
    t = os.path.join(work, "cover")
    os.makedirs(os.path.join(t, "nes", "src"), exist_ok=True)
    os.makedirs(os.path.join(t, "nes", "build"), exist_ok=True)

    def link(src, dst):
        if not os.path.lexists(dst):
            os.symlink(os.path.abspath(src), dst)
    link(os.path.join(nes_dir, "..", "fsub2"), os.path.join(t, "fsub2"))
    for f in ("Makefile", "nes.cfg", "tools"):
        link(os.path.join(nes_dir, f), os.path.join(t, "nes", f))
    for f in os.listdir(os.path.join(nes_dir, "build")):
        if not re.match(r"main\.|fixed\.|fsub\.", f):
            link(os.path.join(nes_dir, "build", f), os.path.join(t, "nes", "build", f))
    for f in os.listdir(os.path.join(nes_dir, "src")):
        if f != "drive.s":
            link(os.path.join(nes_dir, "src", f), os.path.join(t, "nes", "src", f))
    marks, outl, on = [], [".macpack longbranch"], False
    for no, line in enumerate(open(os.path.join(nes_dir, "src", "drive.s")).read().split("\n"), 1):
        code = line.split(";")[0].rstrip()
        if code.startswith(".proc InitCar"):
            on = True
        if not on or not code.strip():
            outl.append(line)
            continue

        def mark():
            marks.append((no, line.strip()))
            outl.append(f"    sta cov + {len(marks) - 1}")
        m = re.match(r"^(@\w+:|:|\.proc \w+)\s*(.*)$", code)
        if m and not m.group(1).startswith(".proc") and not m.group(2):
            outl.append(line)                           # a label alone
            mark()
            continue
        if m and m.group(1).startswith(".proc"):
            outl.append(line)
            mark()
            continue
        if m and m.group(2):                            # ":   lda x": the label, the mark, the rest
            outl.append(m.group(1))
            mark()
            code = "    " + m.group(2)
        b = re.match(r"^\s+(b\w\w)\s+(\S+)$", code)
        if b and b.group(1) in BRANCHES:
            if b.group(2).startswith(":"):
                outl.append(code)
            else:
                outl.append(f"    {BRANCHES[b.group(1)]} {b.group(2)}")
            if "(always)" not in line:
                mark()
        else:
            outl.append(code)
    outl += ['.segment "WBSS"', f"cov: .res {len(marks)}"]
    with open(os.path.join(t, "nes", "src", "drive.s"), "w") as f:
        f.write("\n".join(outl) + "\n")
    r = subprocess.run(["make", "-C", os.path.join(t, "nes"), "OUT=out", "PY=" + sys.executable],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("the marked drive.s did not build:\n" + r.stdout[-800:] + r.stderr[-1500:])
    return os.path.join(t, "nes", "out", "fsub.nes"), marks


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", default=os.path.join(HERE, "..", "build", "fsub.nes"))
    ap.add_argument("--frames", type=int, default=2400)
    ap.add_argument("--drivers", default="auto,weave,wall,rand")
    ap.add_argument("--tracks", default="0,1,2,3,4")
    ap.add_argument("--cars", default="0,1,2,3")
    ap.add_argument("--script", action="append",
                    help="a script of gbtrace.cjs's instead of the drivers (e.g. B:0-999,U:300-300); may be repeated")
    ap.add_argument("--cost", metavar="NODRIVE_ROM")
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--cover", action="store_true")
    ap.add_argument("--marks", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--one", nargs=2, metavar=("STEPS", "OUT.json"), help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.one:
        res = one(args.rom, args.one[0], args.v, cost=bool(args.cost), cover=args.marks)
        json.dump(res, open(args.one[1], "w"))
        return 0

    keep = os.environ.get("KEEP")
    work = keep or tempfile.mkdtemp(prefix="check_drive.")
    os.makedirs(work, exist_ok=True)
    scripts = args.script if args.script else [f"{d}:0-99999" for d in args.drivers.split(",")]
    runs = [(t, c, s) for t in map(int, args.tracks.split(",")) for c in map(int, args.cars.split(",")) for s in scripts]

    marks = []
    if args.cover:
        args.rom, marks = cover_build(work)
    hits = [0] * len(marks)

    def run(job):
        t, c, s = job
        tag = f"t{t}c{c}n{scripts.index(s)}{re.sub(r'[^A-Za-z0-9]', '', s)[:16]}"
        steps = os.path.join(work, tag + ".steps")
        env = dict(os.environ, TRACK=str(t), CAR=str(c))
        r = subprocess.run(["node", os.path.join(HERE, "gbsteps.cjs"), str(args.frames), s, steps],
                           env=env, capture_output=True, text=True)
        if r.returncode:
            return job, {"error": r.stderr.strip()[-400:]}
        res = []
        for rom in ([args.rom, args.cost] if args.cost else [args.rom]):
            outp = os.path.join(work, tag + ".json")
            cmd = [sys.executable, os.path.abspath(__file__), "--rom", rom, "--one", steps, outp]
            if args.v:
                cmd.append("-v")
            if args.cost:                               # (both: only the idle turns are read)
                cmd += ["--cost", rom]
            if marks:
                cmd += ["--marks", str(len(marks))]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode:
                return job, {"error": (r.stderr or r.stdout).strip()[-600:]}
            res.append(json.load(open(outp)))
            os.remove(outp)
        if not keep:
            os.remove(steps)
        if args.cost:
            res[0]["base"] = res[1]["idle"]
        return job, res[0]

    total = bad = steps_n = 0
    between = {}
    costs = []
    with ThreadPoolExecutor(max_workers=max(1, args.j)) as pool:
        for (t, c, s), res in pool.map(run, runs):
            name = f"track {t} car {c} {s.split(':')[0] if not args.script else s}"
            if "error" in res:
                print(f"{name}: FAILED: {res['error']}")
                bad += 1
                continue
            if args.cost:
                import numpy as np
                a, b = np.array(res["idle"]), np.array(res["base"])
                ok = (a >= 0) & (b >= 0)
                costs.append((b[ok] - a[ok]) * 14)
                print(f"{name}: {ok.sum()} steps; Drive costs {costs[-1].mean():.0f} cycles a step on average, "
                      f"{costs[-1].max()} at most, {costs[-1].min()} at least")
                continue
            for j, h in enumerate(res.get("hit", [])):
                hits[j] += h
            total += res["diffs"]
            steps_n += res["steps"]
            bad += bool(res["diffs"] or [m for m in res["setup"] if not m.startswith("the trace")])
            for k, v in res["between"].items():
                between[k] = between.get(k, 0) + v
            print(f"{name}: {res['steps']} steps, {res['diffs']} differences"
                  + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(res["by_name"].items())) + ")" if res["diffs"] else "")
                  + f"; {res['end']}")
            for m in res["setup"] + res["first"]:
                print("    " + m)
    if args.cost:
        import numpy as np
        if not keep:
            shutil.rmtree(work, ignore_errors=True)
        allc = np.concatenate(costs)
        print(f"check_drive: Drive costs {allc.mean():.0f} cycles a step on average, {allc.max()} at most "
              f"(the 99th percentile {np.percentile(allc, 99):.0f}), over {len(allc)} steps")
        return 0
    print(f"check_drive: {len(runs)} races, {steps_n} steps, {total} differences"
          + (f", {bad} races not clean" if bad else ""))
    if marks:
        missed = [marks[j] for j in range(len(marks)) if not hits[j]]
        print(f"    of the {len(marks)} ways through drive.s (labels, and each side of each branch), "
              f"{len(marks) - len(missed)} were gone" + (", not these:" if missed else ""))
        for no, line in missed:
            print(f"        drive.s:{no}: {line}")
    if between:
        print("    the car's variables the Game Boy's other modules changed between two Drives (put in from its "
              "trace): " + ", ".join(f"{k} {v}" for k, v in sorted(between.items())))
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
