#!/usr/bin/env python3
"""Check the ROM's road against the reference, bit for bit: for car states put into its RAM
(the test mode), the spans of both edges on every line and all 64 scroll records; then the
picture itself, each ground scanline against the ground's map shown as its record says.

usage: ref.py [ROM] [N] [TRACK]        (random states; or STATES=file.json with a list of
                                        [s, a, theta] as the Game Boy's wS, wA, wTheta >> 8)
"""
import json
import os
import pickle
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesfin as F
import nesroad as R
from nesrun import Nes

GROUND_Y = 88
RECS, REC0 = 69, 3                      # (src/defs.inc)
GREY = {(0, 0, 0): 0}


def expect(pics, levels, g, S, A, THETA, gap=None):
    p = R.frame_params(S, A, THETA, 3 * levels[(S >> 16) & 63])
    left, right = R.render_spans(pics[p["si"]][p["cell"]], p)
    combos = F.combos(g, (S >> 12) & 255, (S >> 8) & 255)
    recs = F.finalize(g, left, right, combos)
    return p, left, right, F.gap_scroll(g, recs, left, right, [combos[i] for i in range(64)], gap)


def main():
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    t = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    build = os.path.dirname(os.path.abspath(rom))
    track = R.gb.load_tracks()[t]
    levels = R.gb.chunk_levels(track)
    g = F.ground(F.style_of(track))
    with open(os.path.join(HERE, "..", "build", f"road{t}.pkl"), "rb") as f:
        _stamp, pics = pickle.load(f)
    nes = Nes(rom)
    sym = nes.labels(os.path.join(build, "fsub.lbl"))
    nes.start(wTrack=t, wColour=0)
    rnd = random.Random(5 + t)
    if os.environ.get("STATES"):
        states = json.load(open(os.environ["STATES"]))[:n]
    else:
        states = [(rnd.randrange(R.LAP * 256), rnd.randrange(-11000, 11000),
                   rnd.randrange(-R.THETA_MAX * 256, R.THETA_MAX * 256)) for _ in range(n)]
    nes.poke("tMode", 1)
    nes.poke("wTrack", t)
    nes.run(6)                                      # (a picture begun before that is done with)
    bad = badpix = 0
    idle = []
    px = g.px
    gpx = F.gap_picture(g)
    for k, (S, A, THETA) in enumerate(states):
        gap = (rnd.randrange(R.D_TOP, R.D_END), rnd.randrange(1, 30)) if k % 3 == 2 else (0, 0)
        gap = (gap[0], min(gap[1], R.D_END - gap[0]))
        nes.poke("hGapD", gap[0])
        nes.poke("hGapN", gap[1])
        nes.poke("wS", S, S >> 8, S >> 16)
        nes.poke("wA", A, A >> 8)
        nes.poke("wTheta", 0, THETA, THETA >> 8)
        done = nes.peek("tDone")
        nes.poke("tReq", 1)
        for _ in range(12):
            nes.run()
            if nes.peek("tDone") != done and not nes.peek("ready"):
                break
        else:
            print("the ROM did not draw state", k)
            return 1
        nes.run()                                    # (the frame after the buffer went up)
        idle.append(nes.peek("tIdle") | nes.peek("tIdle", off=1) << 8)
        p, left, right, recs = expect(pics, levels, g, S, A, THETA, gap)
        errs = []
        got_p = (nes.peek("rSi"), nes.peek("rCell"), nes.peek("rSub"), nes.peek("rFwd"),
                 nes.peek("rKa") | nes.peek("rKa", off=1) << 8, nes.peek("rNeg") >> 7,
                 (nes.peek("rBase") | nes.peek("rBase", off=1) << 8) - sym_const["XH_START"])
        want_p = (p["si"], p["cell"], p["sub"], p["ti"], p["ka"], int(p["neg"]) if p["ka"] else got_p[5], p["xadj"])
        if got_p != want_p:
            errs.append(f"params {got_p} want {want_p}")
        ll, lh, rl, rh = (nes.peek(nm, 64) for nm in ("spanLL", "spanLH", "spanRL", "spanRH"))
        for i in range(64):
            d = i + R.D_TOP
            got = (ll[i] | lh[i] << 8, rl[i] | rh[i] << 8)
            if got != (left[d], right[d]):
                errs.append(f"span line {d}: got {got} want {(left[d], right[d])}")
                break
        buf = "bufA" if nes.peek("back") else "bufB"            # (the one that went up)
        lines = [i for i in range(64) if F.has_record(i)]
        got_recs = F.read_records(nes, buf, (REC0 + i for i in lines))
        for k2, i in enumerate(lines):
            if got_recs[k2] != recs[k2]:
                errs.append(f"record of line {i}: got {got_recs[k2]} want {recs[k2]}")
                break
        # the picture: a line's first scanline shows row m from x, the ones after it the next rows
        frame = nes.frame
        wrong = 0
        for i, (nt, m, x8, lo, bank) in zip(lines, recs):
            x = x8 | (256 if nt & 4 else 0)
            pic, m0 = (gpx, F.GAP_ROW) if nt & 8 else (px, 0)
            combo = bank - g.page0 - len(g.pairs) * g.band_of[(m - m0) // 8]
            sa, sb = g.pairs[combo]
            lut = np.array([3 - g.c0, 2, 3 - sa, 3 - sb])
            for k2 in range(4 if i >= F.QUAD_FROM else 2):
                if k2 and "Timed" in sym and 40 <= i < 49 and (i - 40) % 3 < 2:
                    delta = (recs[i + 1][2] - x8 + 128) % 256 - 128
                    if abs(delta) < 16:
                        x += (delta + 1) // 2
                row = lut[pic[m - m0 + k2, (np.arange(256) + x) % pic.shape[1]]]
                line = frame[GROUND_Y + 2 * i + k2]
                got = GREYS[line[:, 0]]
                if (got != row).any():
                    wrong += 1
                    if not errs:
                        cols = np.nonzero(got != row)[0]
                        errs.append(f"picture line {GROUND_Y + 2 * i + k2} (line {i}, row {m + k2}): "
                                    f"{len(cols)} px differ, first at x {cols[0]}")
        badpix += wrong > 0
        if errs:
            bad += 1
            if bad <= 6:
                print(f"state {k}: s={S / 256:.1f} a={A / 256:.2f} theta={THETA / 256:.2f}: " + "; ".join(errs[:3]))
    idle = np.array(idle)
    print(f"ref: {len(states)} states on track {t}, {bad} differ ({badpix} by their picture); "
          f"time to spare in two frames: {idle.mean() * 14:.0f} cycles on average, {idle.min() * 14} at least")
    return 1 if bad else 0


sym_const = json.load(open(os.path.join(HERE, "..", "build", "layout.json")))
# the four greys of the test palette ($0F, $00, $10, $30) as the emulator shows them -> entry
GREYS = np.full(256, 9)
for lo_, hi_, n_ in ((0, 40, 0), (60, 130, 1), (150, 200, 2), (230, 256, 3)):
    GREYS[lo_:hi_] = n_


if __name__ == "__main__":
    sys.exit(main())
