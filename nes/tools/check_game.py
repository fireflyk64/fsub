#!/usr/bin/env python3
"""The whole game against the Game Boy's, picture for picture.

The Game Boy's side is the original Game Boy's build of fsub2 run by tools/gbtrace.cjs (its
scripted drivers, the menu's lines; MORTAL=1 always: the energy is the game's own), all its RAM
after every frame.  Each picture it made (gbtrace.py: hFrame went up) gives the keys its steps
saw and how many steps it had (hStepsN); the pictures made while Start was still held, before
the trace's first frame, come from the trace's head ("pre").

The NES's side is the ROM in its test mode 3 (src/main.s): play in every way (the status bar,
the course map, the game's steps, the picture with every sprite, the sky, the scenery, the
ice), but the keys and the number of steps for each picture are put in (tKeys, tNew, tSteps,
tReq) and not read from the pad or the frames gone by.  The race is started from the menu with
the same lines (nes.start: wTrack, wCar, wLevel, wMode; wColour 0, the Game Boy's).

After every picture every variable the two have by name (a "w" or "h" name here is the Game
Boy's, same size, same meaning: PORTING.md) is compared byte for byte: sizes from the Game
Boy's declarations (ds) in fsub2/src, which are checked against the room the NES's label file
gives each.  What is left out is in EXCLUDE (whole variables) and EXCLUDE_BYTES (fields of a
record), each with the reason; nothing else.  A difference is printed and the NES is then made
the Game Boy's again (that variable), so that one cause is one line and the rest runs on.

The Game Boy takes nothing from its hardware in the game's logic: hRand (the menu's frame
count) is read by nothing of the game; rLY and hTicks are read only by PlaceRivals, for whether
the picture is late, which is the drawing's (EXCLUDE: the rivals' drawn fields).

POKE=name[+off]=value@frame (as gbtrace.cjs) is done on both: on the NES before the picture
whose steps come first after that frame (a poke must fall between two pictures: it is told if
not).

usage: check_game.py [--tracks 0,1,2,3,4] [--drivers auto,weave,wall,rand,racer] [--cars 0]
                     [--levels 3] [--modes 0] [--frames 2400] [--poke P] [--nose D|U]
                     [--second] [-j 3] [-v] [--keep DIR] [--first N]
       --second: the race is the NES's second (one raced first, then Select and Start to the
                 menu), as a player's next race is
       every combination of the lists is a run; prints a line a run and the differences.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
NES_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
GBDIR = os.environ.get("GBDIR", os.path.expanduser("~/dev/fsub/fsub2"))
PY = sys.executable

# the Game Boy's constants its declarations use
CONSTS = {"R_SIZE": 16, "NUM_RIVALS": 7, "NSEG": 5, "O_SIZE": 8, "OBJ_SLOTS": 2, "LINK_N": 9}

# Left out, whole, and why.
EXCLUDE = {
    # the menu's own (kept from race to race; the menu is each machine's)
    "wEngine": "the menu's ENGINE line: the NES's menu keeps its own",
    "wColour": "the menu's COLOUR line: the NES's starts at AFTERNOON; 0 is put in",
    "wMenuRow": "the menu's cursor", "hMenuI": "the menu's", "hMenuWas": "the menu's",
    "hRand": "the menu's frame count (read by nothing of the game)",
    "wKeptEnd": "a marker (the end of what a race's start keeps), not a variable",
    # the screen's own
    "hSkyX": "the sky's scroll: the NES's is 1 5/8 of the Game Boy's pixels",
    "wMapX": "the course map's places: this screen's pixels",
    "wMapY": "the course map's places: this screen's pixels",
    "wMapSprite": "the player's mark on the course map: sprite y and x on each screen",
    "wLateCount": "a meter: pictures the rivals were left as they were (each machine's timing)",
    "hRlate": "this picture is late (each machine's timing: rLY, hTicks on the Game Boy)",
    "hGapD": "the gap's ground line on each screen", "hGapN": "the gap's lines on each screen",
    "hShown": "PlaceRivals: cars drawn so far this picture (which are on each screen)",
    "wFadeLeft": "pictures left of the ground's colours turning to a new scenery: the NES turns its "
                 "two colours over 120 (scene.s FADE_PICTURES), the Game Boy its 62 over 124; read by "
                 "nothing but SceneStep",
    "wIceLeft": "pictures left of the road's colour turning to ice or back: 8 on the NES (scene.s "
                "ICE_PICTURES), 32 on the Game Boy; read by nothing but IceStep",
}
# The drawing's own (PlaceRivals, Project, ProjectLine, MoreRoad and PlaceObjects: fsub2's
# rivals.asm from PlaceRivals on, objects.asm's PlaceObjects), made afresh for each picture from
# each screen's lines and never read by the game's steps (the Game Boy's sources were searched
# for every reader: all in those routines).  What they hold after a picture is the last car or
# thing drawn on that screen.
for _n in ("wSegZ wSegPhi wSegC wSegCos wSegIdx wSegSign wNSeg wSegGone hRo hRk hRlen hRt hRd hRw "
           "hRpal hRa hRturn hRflag hRi hRiv hSk hSc hPhi hZ").split():
    EXCLUDE[_n] = "the drawing's scratch (PlaceRivals, Project, MoreRoad, PlaceObjects): each screen's lines"
# Fields of records left out, and why: name -> (record size, {byte: reason})
EXCLUDE_BYTES = {
    "wRivals": (16, {9: "R_D: the ground line the rival was last drawn on (each screen's lines)",
                     10: "R_X: its x on the screen (each screen's)",
                     14: "R_TURN: seen turned, written and read only by PlaceRivals (Project's lean, "
                         "on the Game Boy not worked out in a picture running late: rLY)"}),
    "wObjs": (8, {4: "O_D: the ground line the thing was last drawn on (each screen's lines)",
                  5: "O_X: its x on the screen (each screen's)",
                  7: "O_XH: the NES's x's high byte (spare on the Game Boy)"}),
}


# R_HOP, a rival's frames left of its flight off a jump pad, is set by the steps (MoveRivals:
# HOP_TIME at a pad, and over the gap) and counted down by the drawing: PlaceRivals takes one
# off each picture the car is drawn (fsub2 rivals.asm .emitted; rivals.s the same), so it
# depends on whether the car is on each screen (and, on the Game Boy, whether the picture ran
# late and the car was left out).  Read by the steps only at the gap ("not down past the top
# of its flight": 0, or under HOP_TIME / 2, is set) and by the drawing (the arc).  So a
# difference in it is let through only in a picture where one machine drew that rival (R_D
# not 0 after the picture) and the other did not; any other is a difference.
R_HOP, R_D = 13, 9


def gb_rom_sym(name):
    for line in open(os.path.join(GBDIR, "build", "dmg", "fsub2.sym")):
        p = line.split()
        if len(p) == 2 and p[1] == name:
            return int(p[0].split(":")[1], 16)
    raise KeyError(name)


# Compared through a map, the Game Boy's bytes -> the NES's: name -> (why, function)
def _sfx_ptr(b):
    """wSfxPtr: the Game Boy's is an address in its ROM (SfxSeqs' bytes), the NES's the offset
    in SfxData and 1 while an effect plays (sound.s).  The offset is the address less SfxSeqs'
    first byte's (SfxData's first is the same sound's), as a byte.  While none plays (the high
    byte 0) the low byte is read by neither (an effect's start sets it first): None, not
    compared."""
    if not b[1]:
        return [None, 0]
    return [(b[0] - (gb_rom_sym("SfxSeqs.skid") & 255)) & 255, 1]


MAPPED = {"wSfxPtr": _sfx_ptr}


def gb_vars():
    """The Game Boy's work RAM and HRAM variables: name -> (address, size)."""
    sym = {}
    for line in open(os.path.join(GBDIR, "build", "dmg", "fsub2.sym")):
        m = re.match(r"^([0-9a-f]+):([0-9a-f]+) (\S+)", line, re.I)
        if m and "." not in m.group(3):
            a = int(m.group(2), 16)
            if 0xC000 <= a < 0xE000 or 0xFF80 <= a < 0xFFFF:
                sym[m.group(3)] = a
    size = {}
    for f in os.listdir(os.path.join(GBDIR, "src")):
        if f.endswith(".asm"):
            for line in open(os.path.join(GBDIR, "src", f)):
                m = re.match(r"^\s*(\w+):+\s+ds\s+([^;]+)", line)
                if m:
                    try:
                        size[m.group(1)] = int(eval(m.group(2), {}, dict(CONSTS)))
                    except Exception:
                        pass
    return {n: (a, size.get(n)) for n, a in sym.items()}


def nes_vars(lbl):
    """The NES's RAM labels: name -> (address, room up to the next label)."""
    sym = {}
    for line in open(lbl):
        p = line.split()
        if len(p) == 3 and p[0] == "al":
            a = int(p[1], 16)
            if a < 0x0800 or 0x6000 <= a < 0x8000:
                sym[p[2].lstrip(".")] = a
    addrs = sorted(set(sym.values()))
    nxt = {a: b for a, b in zip(addrs, addrs[1:] + [0x8000])}
    return {n: (a, nxt[a] - a) for n, a in sym.items()}


def table(lbl):
    """What is compared: [(name, size, {byte: reason})], and notes on the set-up."""
    gb, nes = gb_vars(), nes_vars(lbl)
    out, notes = [], []
    for n in sorted(set(gb) & set(nes), key=lambda n: gb[n][0]):
        if n in EXCLUDE:
            continue
        size = gb[n][1]
        if size is None:
            notes.append(f"{n}: no declaration of the Game Boy's: left out")
            continue
        if nes[n][1] < size:
            notes.append(f"{n}: {size} bytes on the Game Boy, room for {nes[n][1]} here")
            size = nes[n][1]
        skip = {}
        if n in EXCLUDE_BYTES:
            rs, fields = EXCLUDE_BYTES[n]
            skip = {i: fields[i % rs] for i in range(size) if i % rs in fields}
        out.append((n, size, skip))
    return out, notes


def gb_trace(path, frames, script, env):
    e = dict(os.environ, GBDIR=GBDIR, MORTAL="1")
    e.update(env)
    r = subprocess.run(["node", os.path.join(HERE, "gbtrace.cjs"), str(frames), script, path], env=e,
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return r.stdout.strip().splitlines()[-1]


def pictures(tr):
    """[(keys, new, steps, frame or None)]: every picture of the race from its first, with the
    trace's frame it was finished in (None: before the trace)."""
    from gbtrace import Picture  # noqa: F401
    pre = tr.info.get("pre")
    if pre is None:
        raise SystemExit("the trace has no head of the race's start (gbtrace.cjs too old)")
    out = []
    frame0 = tr.get(0, "hFrame")
    # the pictures finished while Start was held: from hFrame 0 (cleared by the race's start)
    last, prev = None, 0xFF
    for hf, hd, sn, keys in pre:
        if last is not None and hf != last and hf <= frame0 and hf >= 1:
            out.append([keys, keys & ~prev & 255, sn, None])
            prev = keys
        last = hf
    if len(out) != frame0:
        raise RuntimeError(f"the start: {len(out)} pictures in the trace's head for hFrame {frame0}")
    for p in tr.pictures():
        out.append([p.keys, p.keys & ~prev & 255, p.steps, p.f])
        prev = p.keys
    # the steps add up to hDriven at every picture of the trace
    total = 0
    for k, (keys, new, steps, f) in enumerate(out):
        total += steps
        if f is not None and tr.get(f, "hDriven") != total & 255:
            raise RuntimeError(f"picture {k} (frame {f}): hDriven {tr.get(f, 'hDriven')}, steps add to {total}")
    return out


def one(args):
    """One run: the Game Boy's trace, then the NES picture for picture."""
    from gbtrace import Trace
    from nesrun import Nes
    t, car, level, mode, script = args.one_run
    work = args.keep or tempfile.mkdtemp(prefix="check_game.")
    os.makedirs(work, exist_ok=True)
    tag = f"t{t}c{car}l{level}m{mode}{re.sub(r'[^A-Za-z0-9]', '', script)[:24]}"
    path = os.path.join(work, tag + ".trace")
    env = {"TRACK": str(t), "CAR": str(car), "LEVEL": str(level), "MODE": str(mode)}
    if args.poke:
        env["POKE"] = args.poke
    if args.nose:
        env["NOSE"] = args.nose
    gb_trace(path, args.frames, script, env)
    tr = Trace(path)
    pics = pictures(tr)
    rom = args.rom
    lbl = os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl")
    cmp_list, notes = table(lbl)
    nes = Nes(rom)
    nes.labels(lbl)
    if args.second:                             # a race first (another track and car, the gas
        nes.start(wTrack=(t + 1) % 5, wCar=(car + 1) % 4, wLevel=level, wMode=mode, wColour=0)
        nes.pad = 1                             # held: libretro's B), then Select and Start: the menu
        nes.run(300)
        nes.pad = (1 << 2) | (1 << 3)
        nes.run(3)
        nes.pad = 0
        nes.run(10)
        if not nes.peek("inMenu"):
            raise RuntimeError("--second: Select and Start did not bring the menu")
    nes.start(wTrack=t, wCar=car, wLevel=level, wMode=mode, wColour=0, tMode=3)
    pokes = []
    for pk in (args.poke or "").split(","):
        m = re.match(r"^(\w+)(?:\+(\d+))?=(\d+)@(\d+)$", pk)
        if m:
            pokes.append((m.group(1), int(m.group(2) or 0), int(m.group(3)), int(m.group(4))))
    # a poke at frame F is seen from the step after hDriven at frame F - 1
    poke_at = {}
    for name, off, v, f in pokes:
        d = tr.get(f - 1, "hDriven") if f > 0 else None
        total, k = 0, 0
        while k < len(pics) and (total & 255) != d:
            total += pics[k][2]
            k += 1
        if k >= len(pics):
            notes.append(f"POKE {name}@{f}: falls inside a picture: not done on the NES")
            continue
        poke_at.setdefault(k, []).append((name, off, v))

    res = {"pictures": 0, "steps": 0, "diffs": 0, "by_name": {}, "first": [], "notes": notes,
           "compared": len(cmp_list), "bytes": sum(s - len(k) for _, s, k in cmp_list)}

    def request():
        done = nes.peek("tDone")
        nes.poke("tReq", 1)
        for _ in range(12):
            nes.run()
            if nes.peek("tDone") != done:
                return
        raise RuntimeError("the ROM did not answer")

    for k, (keys, new, steps, f) in enumerate(pics):
        for name, off, v in poke_at.get(k, []):
            nes.poke(name, v, off=off)
        nes.poke("tKeys", keys)
        nes.poke("tNew", new)
        nes.poke("tSteps", steps)
        request()
        res["steps"] += steps
        if f is None:
            continue
        res["pictures"] += 1
        for name, size, skip in cmp_list:
            got = nes.peek(name, size) if size > 1 else bytes([nes.peek(name)])
            want = tr.bytes(f, name, size)
            if name in MAPPED:
                want = MAPPED[name](want)
            bad = [i for i in range(size) if want[i] is not None and got[i] != want[i] and i not in skip]
            if name == "wRivals":               # R_HOP: see HOP_DRAWN
                for i in [i for i in bad if i % 16 == R_HOP]:
                    r = i - R_HOP
                    if (got[r + R_D] != 0) != (want[r + R_D] != 0):
                        bad.remove(i)
                        res["hop drawn"] = res.get("hop drawn", 0) + 1
                        nes.poke(name, want[i], off=i)
            if not bad:
                continue
            res["diffs"] += 1
            res["by_name"][name] = res["by_name"].get(name, 0) + 1
            if len(res["first"]) < args.first:
                where = ", ".join(f"+{i} {got[i]:02x}/{want[i]:02x}" for i in bad[:6])
                res["first"].append(f"picture {k} (frame {f}, hDriven {tr.get(f, 'hDriven')}, {steps} steps): "
                                    f"{name} [{where}{' ...' if len(bad) > 6 else ''}] (NES/GB)")
            for i in bad:                       # the Game Boy's again: one cause, one line
                nes.poke(name, want[i], off=i)
    last = pics[-1][3]
    if res.get("hop drawn"):
        notes.append(f"R_HOP: {res['hop drawn']} times one machine drew the rival and the other not (let through)")
    res["end"] = (f"s={tr.get(last, 'wS', 3) / 256:.0f} lap {tr.get(last, 'wLap')}/{tr.get(last, 'wLaps')} "
                  f"state {tr.get(last, 'wState')} place {tr.get(last, 'wPlace')} energy {tr.get(last, 'wHealth')} "
                  f"depart {tr.get(last, 'wDepart')}")
    if not args.keep:
        os.remove(path)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", default=os.path.join(NES_DIR, "build", "fsub.nes"))
    ap.add_argument("--tracks", default="0,1,2,3,4")
    ap.add_argument("--drivers", default="auto,weave,wall,rand,racer")
    ap.add_argument("--script", action="append", help="a gbtrace.cjs script instead of the drivers")
    ap.add_argument("--cars", default="0")
    ap.add_argument("--levels", default="3")
    ap.add_argument("--modes", default="0")
    ap.add_argument("--frames", type=int, default=2400)
    ap.add_argument("--poke", default="")
    ap.add_argument("--nose", default="")
    ap.add_argument("--second", action="store_true")
    ap.add_argument("--first", type=int, default=8, help="differences printed a run")
    ap.add_argument("-j", type=int, default=3)
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--keep")
    ap.add_argument("--list", action="store_true", help="print what is compared and left out")
    ap.add_argument("--one", nargs=6, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.list:
        lbl = os.path.join(os.path.dirname(os.path.abspath(args.rom)), "fsub.lbl")
        cmp_list, notes = table(lbl)
        print(f"{len(cmp_list)} variables, {sum(s - len(k) for _, s, k in cmp_list)} bytes compared:")
        print("  " + " ".join(f"{n}:{s}" for n, s, _ in cmp_list))
        print("left out whole:")
        for n, why in EXCLUDE.items():
            print(f"  {n}: {why}")
        print("left out of records:")
        for n, (rs, fields) in EXCLUDE_BYTES.items():
            for i, why in fields.items():
                print(f"  {n} byte {i} of every {rs}: {why}")
        for m in notes:
            print("  note: " + m)
        return 0
    if args.one:
        t, car, level, mode, script, out = args.one
        args.one_run = (int(t), int(car), int(level), int(mode), script)
        try:
            res = one(args)
        except Exception as e:  # noqa: BLE001
            import traceback
            res = {"error": traceback.format_exc()[-1500:]}
        json.dump(res, open(out, "w"))
        return 0
    scripts = args.script or [f"{d}:0-99999" for d in args.drivers.split(",")]
    runs = [(t, c, lv, md, s) for t in map(int, args.tracks.split(",")) for c in map(int, args.cars.split(","))
            for lv in map(int, args.levels.split(",")) for md in map(int, args.modes.split(",")) for s in scripts]
    work = tempfile.mkdtemp(prefix="check_game.")

    def run(job):
        t, c, lv, md, s = job
        out = os.path.join(work, f"{t}-{c}-{lv}-{md}-{scripts.index(s)}.json")
        cmd = [PY, os.path.abspath(__file__), "--rom", args.rom, "--frames", str(args.frames),
               "--first", str(args.first), "--one", str(t), str(c), str(lv), str(md), s, out]
        for flag in ("poke", "nose", "keep"):
            if getattr(args, flag):
                cmd += [f"--{flag}", getattr(args, flag)]
        if args.second:
            cmd.append("--second")
        r = subprocess.run(cmd, capture_output=True, text=True)
        try:
            return job, json.load(open(out))
        except Exception:  # noqa: BLE001
            return job, {"error": (r.stderr or r.stdout)[-1500:]}

    total = pics = steps = failed = 0
    by_name = {}
    with ThreadPoolExecutor(max_workers=max(1, args.j)) as pool:
        for (t, c, lv, md, s), res in pool.map(run, runs):
            name = f"track {t} car {c} level {lv} mode {md} {s if args.script else s.split(':')[0]}"
            if "error" in res:
                print(f"{name}: FAILED\n{res['error']}", flush=True)
                failed += 1
                continue
            total += res["diffs"]
            pics += res["pictures"]
            steps += res["steps"]
            for k, v in res["by_name"].items():
                by_name[k] = by_name.get(k, 0) + v
            print(f"{name}: {res['pictures']} pictures, {res['steps']} steps, {res['compared']} variables "
                  f"({res['bytes']} bytes), {res['diffs']} differences"
                  + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(res["by_name"].items())) + ")" if res["diffs"] else "")
                  + f"; {res['end']}", flush=True)
            for m in res["notes"] + res["first"]:
                print("    " + m, flush=True)
    print(f"check_game: {len(runs)} runs, {pics} pictures, {steps} steps, {total} differences"
          + (f" ({', '.join(f'{k} {v}' for k, v in sorted(by_name.items()))})" if by_name else "")
          + (f", {failed} runs FAILED" if failed else ""))
    return 1 if total or failed else 0


if __name__ == "__main__":
    sys.exit(main())
