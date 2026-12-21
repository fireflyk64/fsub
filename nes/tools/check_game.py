#!/usr/bin/env python3
"""The whole game against the Game Boy's, picture for picture.

The Game Boy's side is the original Game Boy's build of fsub2 run by tools/gbtrace.cjs (its
scripted drivers, the menu's lines; MORTAL=1, the energy the game's own, but for --suite's
runs that say otherwise), all its RAM after every frame.  Each picture it made (gbtrace.py: hFrame went up) gives the keys its steps
saw and how many steps it had (hStepsN); the pictures made while Start was still held, before
the trace's first frame, come from the trace's head ("pre").

The NES's side is the ROM in its test mode 3 (src/main.s): play in every way (the status bar,
the course map, the game's steps, the picture with every sprite, the sky, the scenery, the
ice), but the keys and the number of steps for each picture are put in (tKeys, tNew, tSteps,
tReq) and not read from the pad or the frames gone by.  The race is started from the menu with
the same lines (nes.start: wTrack, wCar, wLevel, wMode; wEngine and wColour 0: the Game Boy's
original build has no COLOUR line, and its wColour is 0).

After every picture every variable the two have by name (a "w" or "h" name here is the Game
Boy's, same size, same meaning: PORTING.md) is compared byte for byte: sizes from the Game
Boy's declarations (ds) in fsub2/src, which are checked against the room the NES's label file
gives each.  What is left out is in EXCLUDE (whole variables) and EXCLUDE_BYTES (fields of a
record), each with the reason; five are compared through a map (MAPPED: wSfxPtr, wResTile)
or a narrow rule (R_HOP, wSceneNow, wIceShown: in one()); nothing else.  A difference is printed and the NES is then made
the Game Boy's again (that variable), so that one cause is one line and the rest runs on.

The Game Boy takes nothing from its hardware in the game's logic: hRand (the menu's frame
count) is read by nothing of the game; rLY and hTicks are read only by PlaceRivals, for whether
the picture is late, which is the drawing's (EXCLUDE: the rivals' drawn fields, and R_HOP's
rule).  DIV and the timer are read only by link play.

POKE=name[+off]=value@frame (as gbtrace.cjs) is done on both: on the NES before the picture
whose steps come first after that frame (a poke must fall between two pictures: it is told if
not).

A race's first picture (and the two made while Start was held) is not compared: the Game Boy
makes the next picture's steps in the frame the first is finished in, so its RAM then is half
a picture on.  Start past the flag (the same race again) is followed: a picture with Start
and no steps is given, and the new race's from its start.

usage: check_game.py [--tracks 0,1,2,3,4] [--drivers auto,weave,wall,rand,racer] [--cars 0]
                     [--levels 3] [--modes 0] [--frames 2400] [--poke P] [--nose D|U]
                     [--script S ...] [--rotate] [--second] [-j 3] [--keep DIR] [--first N]
         every combination of the lists is a run (--rotate: one driver a combination, in
         turn); --script: gbtrace.cjs scripts in place of the drivers; --second: the race is
         the NES's second (one raced first, then Select and Start to the menu), as a player's
         next race is
       check_game.py --suite all|NAME,...  [--mortal]
         check_objects.py's SUITE (every thing on the road, the gaps, races to the flag and
         past it, ranked out, the wreck, PRACTICE ...), MORTAL as each run says (the energy
         of the others topped up after every picture, as gbtrace.cjs does every frame), or
         every one MORTAL
       check_game.py --list      what is compared, what is left out and why
   prints a line a run, the first differences, and what the narrow rules let through.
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
    "wMenuRow": "the menu's cursor", "hMenuI": "the menu's", "hMenuWas": "the menu's",
    "hRand": "the menu's frame count (read by nothing of the game)",
    "wKeptEnd": "a marker (the end of what a race's start keeps), not a variable",
    # the engine's note: each machine's own since 2026-12-21 (the owner, of the sounds sent to
    # compare: "put 2 into the gameboys and 6 into the NES": the Game Boys have build Z's note,
    # the NES the one after F-Zero's)
    "wRev": "the engine note's rev: the two machines' notes are not the same one",
    "hEngineMode": "the engine's voice: the NES's has a third, the kick",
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
    # (wSceneNow, the scenery the colours are turning to, is read by nothing but SceneStep,
    # which takes up a new one only when the fade is over: so with the fades' lengths
    # different it may change a few pictures apart.  A difference is let through only while
    # either machine's fade runs: in one_run.)
    # (wIceShown, whether the road is drawn as ice, likewise: read by nothing but IceStep,
    # which takes up a change only when the turning is over; the car's own wIce, which Drive
    # reads, is worked out afresh every picture and compared.)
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
STATE_DONE, PADF_START = 2, 8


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


def _res_tile(b, tr, f):
    """wResTile, the place's tiles up past the flag: the Game Boy's ResultTiles puts one more up
    at the start of each picture, before its steps (MainLoop); the NES's PlaceResult at the end
    of PlaceRivals, after them, on the same test (wDepart, under RESULT_TILES 12).  So the
    steps of every picture see the same count, and at a picture's end the NES's is the Game
    Boy's after its next ResultTiles."""
    return [b[0] + 1 if tr.get(f, "wDepart") and b[0] < 12 else b[0]]


MAPPED = {"wSfxPtr": lambda b, tr, f: _sfx_ptr(b), "wResTile": _res_tile}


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


# Tables in the game's banks that are the Game Boy's byte for byte (drive.s's, made by
# tools/gen_drive.py): here, and the Game Boy's label
TABLES = [("RSinTab", "RSinTab", 256), ("SecTab", "SecTab", 256), ("TanTab", "TanTab", 256),
          ("DrvCos", "CosTab", 256), ("DrvSinA", "SinATab", 256), ("AccelTab", "AccelTab", 64),
          ("BrakeTab", "BrakeTab", 64), ("TurnFTab", "TurnFTab", 64)]


def rom_tables(rom):
    """[what differs] between TABLES here and in the Game Boy's ROM."""
    gbsym = {}
    for line in open(os.path.join(GBDIR, "build", "dmg", "fsub2.sym")):
        m = re.match(r"^([0-9a-f]+):([0-9a-f]+) (\S+)", line, re.I)
        if m:
            gbsym[m.group(3)] = (int(m.group(1), 16), int(m.group(2), 16))
    gbrom = open(os.path.join(GBDIR, "build", "dmg", "fsub2.gb"), "rb").read()
    build = os.path.dirname(os.path.abspath(rom))
    game = open(os.path.join(build, "fixed.bin.game"), "rb").read()
    lbl = {}
    for line in open(os.path.join(build, "fsub.lbl")):
        p = line.split()
        if len(p) == 3 and p[0] == "al":
            lbl[p[2].lstrip(".")] = int(p[1], 16)
    out = []
    for mine, theirs, n in TABLES:
        bank, a = gbsym[theirs]
        at = bank * 0x4000 + (a - 0x4000 if a >= 0x4000 else a)
        if game[lbl[mine] - 0x8000:lbl[mine] - 0x8000 + n] != gbrom[at:at + n]:
            out.append(f"table {mine} is not the Game Boy's {theirs}")
    return out


def gb_trace(path, frames, script, env):
    e = dict(os.environ, GBDIR=GBDIR)
    e.pop("MORTAL", None)
    e.update(env)
    r = subprocess.run(["node", os.path.join(HERE, "gbtrace.cjs"), str(frames), script, path], env=e,
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    return r.stdout.strip().splitlines()[-1]


def pictures(tr):
    """[(keys, new, steps, frame, first)]: every picture of the race from its first, with the
    trace's frame it was finished in (None: before the trace; "again": Start past the flag),
    and whether it is a race's first in the trace (the Game Boy makes the second picture's
    steps in the frame the first is done in: it is not compared)."""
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
            out.append([keys, keys & ~prev & 255, sn, None, False])
            prev = keys
        last = hf
    if len(out) != frame0:
        raise RuntimeError(f"the start: {len(out)} pictures in the trace's head for hFrame {frame0}")
    total = sum(p[2] for p in out)
    lastf = 0
    for p in tr.pictures():
        # Start past the flag: the same race again (MainLoop jumps to Start before the steps:
        # that picture is never finished, and the new race's count from 0, hKeys from $FF)
        if tr.get(p.f, "hDriven") != (total + p.steps) & 255 and tr.get(lastf, "wState") >= STATE_DONE \
                and tr.get(p.f, "hFrame") < 8:
            at = next(g for g in range(lastf + 1, p.f + 1) if tr.keys(g) & PADF_START)
            out.append([tr.keys(at), PADF_START, 0, "again", False])
            prev, total = 0xFF, 0
        first = tr.get(p.f, "hFrame") == 1 and total == 0
        out.append([p.keys, p.keys & ~prev & 255, p.steps, p.f, first])
        prev = p.keys
        total += p.steps
        lastf = p.f
        if tr.get(p.f, "hDriven") != total & 255 and not first:
            # (the race's first picture: the second's steps are made in the frame it is done in)
            raise RuntimeError(f"picture {len(out) - 1} (frame {p.f}): hDriven {tr.get(p.f, 'hDriven')}, "
                               f"steps add to {total}")
    return out


def one(run, opts):
    """One run (a dict: track car level mode script frames poke nose mortal second): the Game
    Boy's trace, then the NES picture for picture."""
    from gbtrace import Trace
    from nesrun import Nes
    t, car, level, mode = run["track"], run["car"], run["level"], run["mode"]
    work = opts.keep or tempfile.mkdtemp(prefix="check_game.")
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, re.sub(r"[^A-Za-z0-9_-]", "", run["name"])[:60] + ".trace")
    env = {"TRACK": str(t), "CAR": str(car), "LEVEL": str(level), "MODE": str(mode)}
    if run.get("poke"):
        env["POKE"] = run["poke"]
    if run.get("nose"):
        env["NOSE"] = run["nose"]
    if run.get("mortal", True):
        env["MORTAL"] = "1"
    gb_trace(path, run["frames"], run["script"], env)
    tr = Trace(path)
    pics = pictures(tr)
    rom = opts.rom
    lbl = os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl")
    cmp_list, notes = table(lbl)
    nes = Nes(rom)
    nes.labels(lbl)
    if run.get("second"):                       # a race first (another track and car, the gas
        nes.start(wTrack=(t + 1) % 5, wCar=(car + 1) % 4, wLevel=level, wMode=mode, wColour=0)
        nes.pad = 1                             # held: libretro's B), then Select and Start: the menu
        nes.run(300)
        nes.pad = (1 << 2) | (1 << 3)
        nes.run(3)
        nes.pad = 0
        nes.run(10)
        if not nes.peek("inMenu"):
            raise RuntimeError("second: Select and Start did not bring the menu")
    nes.start(wTrack=t, wCar=car, wLevel=level, wMode=mode, wEngine=0, wColour=0, tMode=3)
    pokes = []
    for pk in (run.get("poke") or "").split(","):
        m = re.match(r"^(\w+)(?:\+(\d+))?=(\d+)@(\d+)$", pk)
        if m:
            pokes.append((m.group(1), int(m.group(2) or 0), int(m.group(3)), int(m.group(4))))
    # a poke at frame F is seen from the step after hDriven at frame F - 1
    poke_at = {}
    before, total = [], 0                       # steps made before each picture
    for p in pics:
        if p[3] == "again":
            total = 0
        before.append(total & 255)
        total += p[2]
    for name, off, v, f in pokes:
        d = tr.get(f - 1, "hDriven") if f > 0 else 0
        k = 0                                   # (the first picture finished from frame f - 1 on)
        while k < len(pics) and not (isinstance(pics[k][3], int) and pics[k][3] >= f - 1):
            k += 1
        while k < len(pics) and before[k] != d:
            k += 1
        if k >= len(pics) or pics[k][3] - f > 3:
            notes.append(f"POKE {name}@{f}: falls inside a picture: not done on the NES")
            continue
        poke_at.setdefault(k, []).append((name, off, v, f))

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

    for k, (keys, new, steps, f, first) in enumerate(pics):
        for name, off, v, pf in poke_at.get(k, []):
            if k == 0 or not isinstance(pics[k - 1][3], int) or pics[k - 1][3] < pf:
                nes.poke(name, v, off=off)
        nes.poke("tKeys", keys)
        nes.poke("tNew", new)
        nes.poke("tSteps", steps)
        if f == "again":                        # (StartRace: no picture, the next request waited for)
            nes.poke("tReq", 1)
            nes.run(12)
            if nes.peek("hFrame") or nes.peek("wState") != 1 or nes.peek("tReq"):
                raise RuntimeError(f"picture {k}: Start past the flag did not start the race again")
            res["again"] = res.get("again", 0) + 1
            continue
        request()
        # a poke seen first by the next picture's steps that on the Game Boy came while this
        # one was still being drawn (its frame done after the poke): this picture's RAM has it
        for name, off, v, pf in poke_at.get(k + 1, []):
            if isinstance(f, int) and f >= pf:
                nes.poke(name, v, off=off)
        res["steps"] += steps
        if not run.get("mortal", True):         # (the trace's driver tops the energy up every
            nes.poke("wHealth", 64)             # frame: after the picture's steps, before the next)
        if f is None or first:
            continue                            # (the race's first picture: see pictures())
        res["pictures"] += 1

        for name, size, skip in cmp_list:
            got = nes.peek(name, size) if size > 1 else bytes([nes.peek(name)])
            want = tr.bytes(f, name, size)
            if name in MAPPED:
                want = MAPPED[name](want, tr, f)
            bad = [i for i in range(size) if want[i] is not None and got[i] != want[i] and i not in skip]
            if name == "wRivals":               # R_HOP: see HOP_DRAWN
                for i in [i for i in bad if i % 16 == R_HOP]:
                    r = i - R_HOP
                    if (got[r + R_D] != 0) != (want[r + R_D] != 0):
                        bad.remove(i)
                        res["hop drawn"] = res.get("hop drawn", 0) + 1
                        nes.poke(name, want[i], off=i)
            if name == "wSceneNow" and bad and (nes.peek("wFadeLeft") or tr.get(f, "wFadeLeft")):
                res["scene fading"] = res.get("scene fading", 0) + 1     # (see EXCLUDE's wFadeLeft)
                nes.poke(name, want[0])
                bad = []
            if name == "wIceShown" and bad and (nes.peek("wIceLeft") or tr.get(f, "wIceLeft")):
                res["ice turning"] = res.get("ice turning", 0) + 1       # (see EXCLUDE's wIceLeft)
                nes.poke(name, want[0])
                bad = []
            if not bad:
                continue
            res["diffs"] += 1
            res["by_name"][name] = res["by_name"].get(name, 0) + 1
            if len(res["first"]) < opts.first:
                where = ", ".join(f"+{i} {got[i]:02x}/{want[i]:02x}" for i in bad[:6])
                res["first"].append(f"picture {k} (frame {f}, hDriven {tr.get(f, 'hDriven')}, {steps} steps): "
                                    f"{name} [{where}{' ...' if len(bad) > 6 else ''}] (NES/GB)")
            for i in bad:                       # the Game Boy's again: one cause, one line
                nes.poke(name, want[i], off=i)
    last = pics[-1][3]
    if res.get("again"):
        notes.append(f"Start past the flag: the same race again {res['again']} times")
    if res.get("scene fading"):
        notes.append(f"wSceneNow: {res['scene fading']} times another scenery taken up while one machine's "
                     "fade still ran (let through)")
    if res.get("ice turning"):
        notes.append(f"wIceShown: {res['ice turning']} times ice or road taken up while one machine's "
                     "turning still ran (let through)")
    if res.get("hop drawn"):
        notes.append(f"R_HOP: {res['hop drawn']} times one machine drew the rival and the other not (let through)")
    res["end"] = (f"s={tr.get(last, 'wS', 3) / 256:.0f} lap {tr.get(last, 'wLap')}/{tr.get(last, 'wLaps')} "
                  f"state {tr.get(last, 'wState')} place {tr.get(last, 'wPlace')} energy {tr.get(last, 'wHealth')} "
                  f"depart {tr.get(last, 'wDepart')}")
    if not opts.keep:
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
    ap.add_argument("--rotate", action="store_true",
                    help="one driver a run, in turn, not every driver for every other choice")
    ap.add_argument("--first", type=int, default=8, help="differences printed a run")
    ap.add_argument("-j", type=int, default=3)
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--keep")
    ap.add_argument("--list", action="store_true", help="print what is compared and left out")
    ap.add_argument("--suite", help="runs of check_objects.py's SUITE (names, or all), as they are there "
                    "(MORTAL as each says; the others' energy topped up as gbtrace.cjs does)")
    ap.add_argument("--mortal", action="store_true", help="with --suite: every run MORTAL")
    ap.add_argument("--one", nargs=2, help=argparse.SUPPRESS)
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
        try:
            res = one(json.load(open(args.one[0])), args)
        except Exception:  # noqa: BLE001
            import traceback
            res = {"error": traceback.format_exc()[-1500:]}
        json.dump(res, open(args.one[1], "w"))
        return 0
    runs = []
    if args.suite:
        from check_objects import SUITE
        for name in (SUITE if args.suite == "all" else args.suite.split(",")):
            frames, script, env = SUITE[name]
            runs.append({"name": name + (" (mortal)" if args.mortal and not env.get("MORTAL") else ""),
                         "track": int(env.get("TRACK", 0)), "car": int(env.get("CAR", 0)),
                         "level": int(env.get("LEVEL", 3)), "mode": int(env.get("MODE", 0)),
                         "script": script, "frames": frames, "poke": env.get("POKE", ""),
                         "nose": env.get("NOSE", ""), "mortal": args.mortal or bool(env.get("MORTAL"))})
    else:
        scripts = args.script or [f"{d}:0-99999" for d in args.drivers.split(",")]
        combos = [(t, c, lv, md, s) for t in map(int, args.tracks.split(",")) for c in map(int, args.cars.split(","))
                  for lv in map(int, args.levels.split(",")) for md in map(int, args.modes.split(",")) for s in scripts]
        if args.rotate:
            combos = [r for i, r in enumerate(combos) if scripts.index(r[4]) == (i // len(scripts)) % len(scripts)]
        for t, c, lv, md, sc in combos:
            runs.append({"name": f"track {t} car {c} level {lv} mode {md} {sc if args.script else sc.split(':')[0]}"
                                 + (" second race" if args.second else ""),
                         "track": t, "car": c, "level": lv, "mode": md, "script": sc, "frames": args.frames,
                         "poke": args.poke, "nose": args.nose, "mortal": True, "second": args.second})
    work = tempfile.mkdtemp(prefix="check_game.")
    failed = 0

    def go(job):
        i, run = job
        inp, out = os.path.join(work, f"{i}.in.json"), os.path.join(work, f"{i}.json")
        json.dump(run, open(inp, "w"))
        cmd = [PY, os.path.abspath(__file__), "--rom", args.rom, "--first", str(args.first), "--one", inp, out]
        if args.keep:
            cmd += ["--keep", args.keep]
        r = subprocess.run(cmd, capture_output=True, text=True)
        try:
            return run, json.load(open(out))
        except Exception:  # noqa: BLE001
            return run, {"error": (r.stderr or r.stdout)[-1500:]}

    for m in rom_tables(args.rom):
        print("set-up: " + m)
        failed += 1
    total = pics = steps = 0
    by_name = {}
    with ThreadPoolExecutor(max_workers=max(1, args.j)) as pool:
        for run, res in pool.map(go, enumerate(runs)):
            name = run["name"]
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
