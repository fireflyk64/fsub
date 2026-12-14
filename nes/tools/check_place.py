#!/usr/bin/env python3
"""Where the cars are drawn (src/rivals.s: PlaceRivals, Project) against the Game Boy's
sprites, picture by picture.

The Game Boy's side is check_rivals.py's capture: all its RAM where PlaceRivals is entered,
and its sprite table where the cars' sprites are done, with which rivals' leans were worked
out and whether the picture was "late" (its two tests of the screen's timing).

The NES's side is the RIVTEST build drawing on request (tMode = 1).  For each picture, in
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
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_rivals as cr  # noqa: E402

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
    sizes = {c["SH_RIV24"]: 24, c["SH_RIV18"]: 18, c["SH_RIV12"]: 12, c["SH_RIV6"]: 6}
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
def prof_build(name, flags):
    import subprocess
    out = os.path.join(cr.NESDIR, "build", name)
    os.makedirs(out, exist_ok=True)
    run = lambda *a: subprocess.run(a, cwd=cr.NESDIR, check=True, capture_output=True)
    run("make", f"PY={sys.executable}", "build/gen.inc", "build/shapes.inc", "build/rival_tabs.inc")
    run(os.path.join(cr.TOOLS, "cc65/bin/ca65"), "-g", *flags, "-I", "build", "-I", "src",
        "-o", f"build/{name}/main.o", "src/main.s")
    run(os.path.join(cr.TOOLS, "cc65/bin/ld65"), "-C", "nes.cfg", "-o", f"build/{name}/fixed.bin",
        "-Ln", f"build/{name}/fsub.lbl", f"build/{name}/main.o")
    run(sys.executable, "tools/pack.py", f"build/{name}/fsub.nes", "build/data.prg", "build/chr.bin",
        f"build/{name}/fixed.bin", f"build/{name}/fixed.bin.game")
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
