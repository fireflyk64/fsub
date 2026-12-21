#!/usr/bin/env python3
"""Check where objects.s draws the things on the road (PlaceObjects, GapLines), picture by
picture along a trace of the Game Boy game.

For every picture of the trace the ROM (the OBJTEST build, as tools/check_objects.py) makes
the game's steps from the Game Boy's state (so its own two slots of things follow the Game
Boy's), then is given the car's state of the Game Boy's picture and draws one (test mode 3,
tSteps 0: the picture alone, PlaceObjects from PlaceRivals), and what PlaceObjects asked PutShape for is read (the test build
notes shape, x, y, palette).  Two comparisons:

1. With the model, exactly: tools/gen_objects.py has PlaceObjects' sums in Python (the road
   ahead by chunk, the ground line from the depth, the x from the ROM's own road edges on
   that line, the shapes by line).  Every shape, every thing's O_D and O_X and the gap's
   lines (hGapD, hGapN) must be the model's, integer for integer.

2. With the Game Boy's picture, numerically: the Game Boy's sprites of the same things (its
   sprite memory after the picture, checked against its own tables first) mapped to this
   screen: x times 1.6 about the middle (128 + 1.6 (x - 80)), a ground line d there at
   scanline 76 + 1.6 d.  Compared: the thing's middle (x), where it stands (a barrier's or
   ramp's bottom edge; a patch's middle line), the left and right ends of a patch's row, the
   size picked, whether it is drawn at all; and the gap's first and last line.

usage: check_objdraw.py [NAME ...]      runs of check_objects.py's SUITE (default: DRAW_RUNS)
       MAXPICS=n  only the first n pictures of each
"""
import json
import os
import sys
import tempfile
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_objects as C  # noqa: E402
import gen_objects as G  # noqa: E402
from gbtrace import Trace  # noqa: E402

DRAW_RUNS = ["hit0", "hit1", "hit2", "hit3", "hit4", "weave2", "rand3", "gap3", "gap4", "dodge3"]
BAR_W = (48, 36, 24, 12, 6)
PATCH_DEPTH = (12, 18, 24)
# the Game Boy's tables (src/objects.asm): y added to the ground line, then (x, tile) pieces
GB_BAR = {0: (1, [(-8, 0), (0, 2), (8, 2), (16, 0)]), 1: (1, [(-8, 4), (0, 6), (8, 6), (16, 4)]),
          2: (1, [(0, 8), (8, 8)]), 3: (1, [(4, 10)]), 4: (1, [(6, 12)])}
GB_BAR_W = (32, 24, 16, 8, 4)
GB_PATCH = {0: (4, [(0, 0), (8, 0)]), 1: (6, [(-8, 2), (0, 2), (8, 2), (16, 2)]),
            2: (8, [(-12, 2), (-4, 4), (4, 4), (12, 4), (20, 2)])}
GB_PATCH_W = (16, 32, 40)
HORIZON_Y = 48


def shape_numbers():
    out = {}
    for line in open(os.path.join(C.NES_DIR, "build", "shapes.inc")):
        p = line.split("=")
        if len(p) == 2 and p[0].strip().startswith("SH_"):
            out[p[0].strip()[3:]] = int(p[1])
    return out


def gb_sprites(kind, d, xb):
    """The Game Boy's sprites for a thing on its line d at x + 48 = xb: (size, the set of
    (y, x, tile) in its sprite memory), or None if it draws none there."""
    b = (xb - 48) & 255
    k = kind & 7
    if k in (3, 5, 6):
        size = 0 if d >= 62 else 1 if d >= 46 else 2 if d >= 31 else 3 if d >= 16 else 4
        yadd, pieces = GB_BAR[size]
        tile = 68 if k != 5 else 36
    else:
        if d >= 64:
            size = 2
        elif d >= 36:
            size = 1
        elif d >= 16:
            size = 0
        else:
            return None
        yadd, pieces = GB_PATCH[size]
        tile = 10 + (k - 1) * 6
    return size, {((HORIZON_Y + d + yadd) & 255, (b + x) & 255, tile + t) for x, t in pieces}


def model_picture(o, s, theta, curve3, hframe, late, air, mark, left, right, sh):
    """PlaceObjects in Python: the ROM's wObjs before the picture -> (the shapes asked for,
    wObjs after)."""
    o = bytearray(o)
    log = []
    road = G.Road(s, theta, curve3)
    if air:
        log.append((sh["SHADOW"], 128, G.CAR_BOTTOM, 3))
    for slot in (0, 1):
        i = slot * 8
        kind = o[i]
        if not kind:
            continue
        if o[i + 2] >= 3:
            o[i + 4] = 0
            continue
        a = o[i + 3] - 256 if o[i + 3] & 128 else o[i + 3]
        d0 = o[i + 4]
        x = None
        if d0 < G.RIV_D16 and late:
            if not d0:
                continue
            d, x = d0, o[i + 5] | o[i + 7] << 8
        elif d0 < G.RIV_D16 and ((slot ^ hframe) & 1):
            if not d0:
                continue
            d = d0
        else:
            d = G.project(road, o[i + 1] | o[i + 2] << 8, a)
        if x is None:
            x = G.project_line(d, a, left, right) if d is not None else None
            if x is None:
                o[i + 4] = 0
                continue
            o[i + 4], o[i + 5], o[i + 7] = d, x & 255, x >> 8
        for name, size, px, py in G.shapes(kind, d, x, left, right):
            log.append((sh[name] + size, px, py, 2 if name == "HEAL" else 3))
    if mark[0]:
        log.append((sh["MARK"], mark[1], mark[0], 0))
    return log, bytes(o)


class Stats:
    def __init__(self):
        self.model_bad = Counter()
        self.first = []
        self.pictures = 0
        self.things = Counter()         # by kind: compared with the Game Boy's
        self.dx, self.dy, self.dl, self.dr = [], [], [], []
        self.dx_on, self.dx_off, self.worst = [], [], []
        self.rows, self.dx_same, self.dx_other, self.dline, self.resid = [], [], [], [], []
        self.dx_up, self.dx_across, self.only = [], [], []
        self.by = {}                    # kind name: (dx, dy lists)
        self.size = Counter()
        self.shown = Counter()
        self.gap = []
        self.gap_shown = Counter()
        self.gb_oam_bad = 0
        self.shadow = 0
        self.shapes = Counter()

    def bad(self, what, text):
        self.model_bad[what] += 1
        if len(self.first) < 10:
            self.first.append(text)


def run(name, outdir, rig, st, sh):
    trace_path, steps_path = C.make_trace(name, outdir)
    t = Trace(trace_path)
    sym = C.gb_symbols(t.info["rom"])
    rig.reset()
    nes = rig.nes
    steps = C.read_steps(steps_path, sym)
    shname = {v: k for k, v in sh.items()}
    maxpics = int(os.environ.get("MAXPICS", "0"))
    first = True
    for pi, p in enumerate(t.pictures()):
        if maxpics and pi >= maxpics:
            break
        f = p.f
        # --- the game's steps up to this picture's
        want = t.get(f, "hDriven")
        todo = []
        for snaps in steps:
            todo.append(snaps)
            if snaps[0].val("hDriven") == want and snaps[0].frame >= f - 4:
                break
        else:
            break
        while todo:
            part, todo = (todo[:1], todo[1:]) if first else (todo[:6], todo[6:])
            first = False
            rig.run(part)
        # --- the picture
        S, TH = t.get(f, "wS", 3), t.get(f, "wTheta", 3)
        hframe = (t.get(f, "hFrame") - 1) & 255
        late = t.get(f, "hRlate")
        for nm, n in (("wS", 3), ("wA", 2), ("wTheta", 3)):
            b = t.bytes(f, nm, n)
            nes.poke(nm, *b)
            for i, v in enumerate(b):
                rig.mirror[nes.sym[nm] + i] = v
        nes.poke("hFrame", hframe)
        nes.poke("tRivLate", late)     # (PlaceRivals takes the Game Boy's answer: rivals.s)
        nes.poke("tPutN", 0)
        before = nes.peek("wObjs", 16)
        nes.poke("tMode", 3)           # (a picture alone, with its sprites: tSteps 0)
        nes.poke("tSteps", 0)
        done = nes.peek("tDone")
        nes.poke("tReq", 1)
        for _ in range(14):
            nes.run()
            if nes.peek("tDone") != done:
                break
        else:
            raise RuntimeError("the ROM did not draw")
        nes.poke("tMode", 2)
        for a in range(nes.sym["wRivals"], nes.sym["wRivals"] + 112):
            rig.mirror.pop(a, None)     # (PlaceRivals counts R_HOP down: the next tape puts it in)
        if pi == 0:                     # (the ROM's own copy of the track's tables, loaded now)
            for nm in ("wThings", "wCurve3"):
                if nes.peek(nm, 64) != t.bytes(f, nm, 64):
                    st.bad("track tables", f"{name}: the ROM's {nm} is not the Game Boy's")
        st.pictures += 1
        n = nes.peek("tPutN")
        raw = nes.peek("tPutLog", 80)
        got = []
        for i in range(0, n, 5):
            x = raw[i + 1] | raw[i + 2] << 8
            got.append((raw[i], x - 65536 if x & 0x8000 else x, raw[i + 3], raw[i + 4]))
        after = nes.peek("wObjs", 16)
        ll, lh, rl, rh = (nes.peek(nm, 64) for nm in ("spanLL", "spanLH", "spanRL", "spanRH"))
        left = [0xFFFF] * G.D_TOP + [ll[i] | lh[i] << 8 for i in range(64)]
        right = [0] * G.D_TOP + [rl[i] | rh[i] << 8 for i in range(64)]
        curve3 = list(nes.peek("wCurve3", 64))
        air = t.get(f, "wAir")
        # --- 1. the model, exactly
        want_log, want_objs = model_picture(before, S, TH, curve3, hframe, late, nes.peek("wAir"),
                                            (nes.peek("wMapSprite"), nes.peek("wMapSprite", off=1)),
                                            left, right, sh)
        if got != want_log:
            st.bad("shapes", f"{name} frame {f}: shapes {got}, the model's {want_log}")
        if after != want_objs:
            st.bad("wObjs", f"{name} frame {f}: wObjs {after.hex()}, the model's {want_objs.hex()}")
        gl = G.gap_lines(S, TH, nes.peek("wGapChunk"))
        gap = (nes.peek("hGapD"), nes.peek("hGapN"))
        if gap != ((gl[0], gl[1] - gl[0]) if gl else (gap[0], 0)):
            st.bad("gap lines", f"{name} frame {f}: hGapD, hGapN {gap}, the model's {gl}")
        for g in got:
            st.shapes[shname.get(g[0], shname.get(max(k for k in shname if k <= g[0])))] += 1
        # --- 2. the Game Boy's picture
        oam = t.bytes(f, "wOam", 160)
        gbs = {(oam[i], oam[i + 1], oam[i + 2]) for i in range(0, 160, 4) if oam[i]}
        gobjs = t.bytes(f, "wObjs", 16)
        if air:
            st.shadow += 1
            if (HORIZON_Y + 80 + 8, 80, 34) not in gbs or not any(g[0] == sh["SHADOW"] for g in got):
                st.gb_oam_bad += 1
        for slot in (0, 1):
            i = slot * 8
            kind = gobjs[i]
            if not kind:
                continue
            k = kind & 7
            kname = {1: "dirt", 2: "recharge", 3: "jump ramp", 4: "boost pad", 5: "barrier", 6: "gap's ramp"}[k]
            gd, gx = gobjs[i + 4], gobjs[i + 5]
            nd, nx = after[i + 4], (after[i + 5] | after[i + 7] << 8) - 768
            nshapes = G.shapes(kind, nd, nx + 768, left, right) if nd else []
            gb = gb_sprites(kind, gd, gx) if gd else None
            if gb and not gb[1] <= gbs:
                st.gb_oam_bad += 1
            if bool(gb) != bool(nshapes):
                far = (gd and gd < 20) or (nd and nd < 16) or (not gd and not nd)
                st.shown[("the Game Boy only" if gb else "the NES only") + (", far off" if far else ", near")] += 1
                if len(st.only) < int(os.environ.get("WORST", "4")) * 3:
                    st.only.append(f"{name} frame {f} slot {slot}: {kname}, the Game Boy's line {gd} x {gx - 48}, "
                                   f"ours line {nd} x {nx}, ahead {gobjs[i + 1] | gobjs[i + 2] << 8}")
                continue
            if not gb:
                continue
            st.shown["both"] += 1
            st.things[kname] += 1
            gxs = gx - 48                                   # its middle on the Game Boy's screen
            ex = 128 + G.GB_X * (gxs - 80)
            if k in (3, 5, 6):
                nsize = nshapes[0][1]
                nl, nr = nx - BAR_W[nsize] / 2, nx + BAR_W[nsize] / 2
                gl_, gr_ = gxs - GB_BAR_W[gb[0]] / 2, gxs + GB_BAR_W[gb[0]] / 2
                ny = nshapes[0][3] + 1                      # one past its bottom row
                ey = 76 + 1.6 * (gd + 1)
            else:
                nsize = 2 if nd >= G.OBJ_D3 else 1 if nd >= G.OBJ_D2 else 0
                nl, nr = min(s_[2] for s_ in nshapes) - 4, max(s_[2] for s_ in nshapes) + 4
                gl_, gr_ = gxs - GB_PATCH_W[gb[0]] / 2, gxs + GB_PATCH_W[gb[0]] / 2
                mid = max(nshapes, key=lambda s_: s_[1])
                ny = mid[3] + 1 - PATCH_DEPTH[mid[1]] / 2   # its middle line
                ey = 76 + 1.6 * gd
            bigger = (nsize < gb[0]) if k in (3, 5, 6) else (nsize > gb[0])
            st.size["the same" if nsize == gb[0] else "a size larger" if bigger else "a size smaller"] += 1
            dx, dy = nx - ex, ny - ey
            # the ground line is a whole number on both machines (ours 1.25 of the Game Boy's):
            # by how much of a line ours is off the Game Boy's, and what that moves x where
            # the road runs across the screen (the middle of the road a line up and down)
            dline = nd - gd / G.GB_LINE
            mid = lambda d_: (left[d_] + right[d_]) / 2 if left[d_] != 0xFFFF and right[d_] else None
            m0, m1 = mid(max(nd - 1, G.D_TOP)), mid(min(nd + 1, G.D_END - 1))
            slope = (m1 - m0) / 2 if m0 is not None and m1 is not None else 0.0
            st.rows.append((abs(dx), dx, dy, dline, slope, f"{name} frame {f} slot {slot}: {kname}, the Game "
                            f"Boy's line {gd} x {gxs}, ours line {nd} x {nx}, late {late}, picture {hframe & 1}"))
            (st.dx_same if abs(dline) <= 0.5 else st.dx_other).append(dx)
            (st.dx_up if abs(slope) < 4 else st.dx_across).append(dx)
            st.dline.append(dline)
            st.dx.append(dx)
            st.dy.append(dy)
            st.by.setdefault(kname, ([], []))
            st.by[kname][0].append(dx)
            st.by[kname][1].append(dy)
            # the Game Boy's road edges on that line stop at its screen's: with one off it, it
            # takes the width a straight road has there
            ge = gd & 0xFE
            off = t.get(f, "wSpanL", 1, ge) == 0 or t.get(f, "wSpanR", 1, ge) == 255
            (st.dx_off if off else st.dx_on).append(dx)
            if nsize == gb[0]:
                st.dl.append(nl - (128 + 1.6 * (gl_ - 80)))
                st.dr.append(nr - (128 + 1.6 * (gr_ - 80)))
        gn, gdd = t.get(f, "hGapN"), t.get(f, "hGapD")
        if gn or gap[1]:
            if bool(gn) != bool(gap[1]):
                st.gap_shown["the Game Boy only" if gn else "the NES only"] += 1
            else:
                st.gap_shown["both"] += 1
                st.gap.append((G.line_y(gap[0]) - (76 + 1.6 * gdd),
                               G.line_y(gap[0] + gap[1]) - (76 + 1.6 * (gdd + gn))))
    bad = sum(rig.diffs.values())
    if bad:
        st.bad("logic", f"{name}: {bad} differences in the steps: {rig.first[:3]}")
    print(f"{name}: {st.pictures} pictures so far", flush=True)


def dist(name, v, unit="px"):
    v = np.array(v, dtype=float)
    if not len(v):
        print(f"    {name}: none")
        return
    a = np.abs(v)
    print(f"    {name}: n {len(v)}, mean {v.mean():+.2f}, sd {v.std():.2f}, |err| <= 1: {100 * (a <= 1).mean():.1f}%, "
          f"<= 2: {100 * (a <= 2).mean():.1f}%, <= 3: {100 * (a <= 3).mean():.1f}%, "
          f"<= 5: {100 * (a <= 5).mean():.1f}%, worst {v[np.argmax(a)]:+.1f} {unit}")


def main():
    names = sys.argv[1:] or DRAW_RUNS
    rig = C.Rig(C.build_test_rom(), keep_drawn=True)
    sh = shape_numbers()
    keep = os.environ.get("OBJTRACES")
    tmp = None
    if not keep:
        tmp = tempfile.TemporaryDirectory()
        keep = tmp.name
    os.makedirs(keep, exist_ok=True)
    st = Stats()
    for name in names:
        run(name, keep, rig, st, sh)
    bad = sum(st.model_bad.values())
    print(f"\ncheck_objdraw: {len(names)} runs, {st.pictures} pictures")
    print(f"1. against the model (shapes, O_D, O_X, the gap's lines): {bad} pictures differ "
          + (str(dict(st.model_bad)) if bad else ""))
    for line in st.first:
        print("   ", line)
    print("   shapes asked for: " + ", ".join(f"{k} {v}" for k, v in sorted(st.shapes.items(), key=str)))
    print("2. against the Game Boy's sprites, mapped to this screen:")
    print("   things drawn by " + ", ".join(f"{k}: {v}" for k, v in sorted(st.shown.items())))
    for line in st.only:
        print("      " + line)
    print("   compared: " + ", ".join(f"{k} {v}" for k, v in sorted(st.things.items()))
          + f"; the Game Boy's sprites not as its tables say: {st.gb_oam_bad}; shadows {st.shadow}")
    print("   the size picked: " + ", ".join(f"{k}: {v}" for k, v in sorted(st.size.items())))
    dist("x of the middle", st.dx)
    dist("  ... both road edges on the Game Boy's screen", st.dx_on)
    dist("  ... one off it", st.dx_off)
    dist("  ... our line within half a line of the Game Boy's", st.dx_same)
    dist("  ... further off (one of the two not placed afresh this picture)", st.dx_other)
    dist("  ... the road there runs up the screen (its middle moves under 4 px a line)", st.dx_up)
    dist("  ... it runs across the screen (4 px a line or more)", st.dx_across)
    dist("  our line - the Game Boy's / 1.25", st.dline, "lines")
    worst = int(os.environ.get("WORST", "4"))
    for row in sorted(st.rows, reverse=True)[:worst]:
        print(f"      dx {row[1]:+.1f} dy {row[2]:+.1f} lines {row[3]:+.2f} slant {row[4]:+.1f} px a line: {row[5]}")
    for row in sorted(st.rows, key=lambda r: -abs(r[2]))[:worst]:
        print(f"      dy {row[2]:+.1f} dx {row[1]:+.1f} lines {row[3]:+.2f} slant {row[4]:+.1f} px a line: {row[5]}")
    dist("y (a barrier's or ramp's foot, a patch's middle line)", st.dy, "scanlines")
    for k, (dx, dy) in sorted(st.by.items()):
        dist(f"  {k}: x", dx)
        dist(f"  {k}: y", dy, "scanlines")
    dist("left end (same size)", st.dl)
    dist("right end (same size)", st.dr)
    print("   the gap's lines shown by " + ", ".join(f"{k}: {v}" for k, v in sorted(st.gap_shown.items())))
    dist("the gap's first scanline", [g[0] for g in st.gap], "scanlines")
    dist("the gap's end", [g[1] for g in st.gap], "scanlines")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(C.safely(main))
